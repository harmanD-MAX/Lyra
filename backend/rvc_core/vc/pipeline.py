import os
import traceback
import logging

logger = logging.getLogger(__name__)

from time import time as ttime

import faiss
import librosa
import numpy as np
import parselmouth
import torch
import torch.nn.functional as F
from scipy import signal

from infer.hubert import extract_hubert_features
from tools.cuda_graph import cuda_graph_enabled, run_cuda_graph

bh, ah = signal.butter(N=5, Wn=48, btype="high", fs=16000)


def change_rms(data1, sr1, data2, sr2, rate):  # 1是输入音频，2是输出音频,rate是2的占比
    # print(data1.max(),data2.max())
    rms1 = librosa.feature.rms(
        y=data1, frame_length=sr1 // 2 * 2, hop_length=sr1 // 2
    )  # 每半秒一个点
    rms2 = librosa.feature.rms(y=data2, frame_length=sr2 // 2 * 2, hop_length=sr2 // 2)
    rms1 = torch.from_numpy(rms1)
    rms1 = F.interpolate(
        rms1.unsqueeze(0), size=data2.shape[0], mode="linear"
    ).squeeze()
    rms2 = torch.from_numpy(rms2)
    rms2 = F.interpolate(
        rms2.unsqueeze(0), size=data2.shape[0], mode="linear"
    ).squeeze()
    rms2 = torch.max(rms2, torch.zeros_like(rms2) + 1e-6)
    data2 *= (
        torch.pow(rms1, torch.tensor(1 - rate))
        * torch.pow(rms2, torch.tensor(rate - 1))
    ).numpy()
    return data2



def _rate_slice(rate, a, b):
    """The index weights for one chunk (a plain number is used as is)."""
    if np.ndim(rate) == 0:
        return rate
    return rate[a:b]


def adaptive_index_rate(audio16k, pitchf, index_rate, hop, fps):
    """
    Per-frame index rate. The index swaps the singer's sound in from short training
    snippets; that works on normal, medium-loud singing but makes soft, breathy lines
    hoarse and long held vowels watery (the snippet changes from frame to frame).
    So the index is leaned on less where the singing is quiet and inside long, steady notes.
    """
    import melody
    from scipy.ndimage import gaussian_filter1d
    n = len(pitchf)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(audio16k, (0, hop * 4)), hop * 4)[::hop][:n]
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms + 1e-9)
    voiced = pitchf > 0
    loud = np.percentile(db[voiced], 90) if voiced.sum() > 20 else np.percentile(db, 95)
    # 0 dB below the loud parts -> full rate, 24 dB below -> 40 %
    quiet = 0.4 + 0.6 * np.clip(1.0 - (loud - db) / 24.0, 0.0, 1.0)
    held = np.ones(n)
    for s, e, _ in melody.segment_notes(pitchf, fps=fps):
        if (e - s) / fps > 0.6:
            edge = int(0.15 * fps)
            held[s + edge: max(s + edge, e - edge)] = 0.55
    w = gaussian_filter1d(np.minimum(quiet, held), sigma=max(1.0, 0.04 * fps))
    return (index_rate * w).astype(np.float32)

class Pipeline(object):
    def __init__(self, tgt_sr, config):
        self.x_pad, self.x_query, self.x_center, self.x_max, self.is_half = (
            config.x_pad,
            config.x_query,
            config.x_center,
            config.x_max,
            config.is_half,
        )
        self.sr = 16000  # hubert输入采样率
        self.window = 160  # 每帧点数
        self.t_pad = self.sr * self.x_pad  # 每条前后pad时间
        self.t_pad_tgt = tgt_sr * self.x_pad
        self.t_pad2 = self.t_pad * 2
        self.t_query = self.sr * self.x_query  # 查询切点前后查询时间
        self.t_center = self.sr * self.x_center  # 查询切点位置
        self.t_max = self.sr * self.x_max  # 免查询时长阈值
        self.device = config.device

    def get_f0(
        self,
        x,
        p_len,
        f0_up_key,
        f0_method,
    ):
        if f0_method not in ("pm", "rmvpe", "fcpe"):
            raise ValueError(f"Unsupported F0 method: {f0_method}")
        time_step = self.window / self.sr * 1000
        f0_min = 50
        f0_max = 1100
        f0_mel_min = 1127 * np.log(1 + f0_min / 700)
        f0_mel_max = 1127 * np.log(1 + f0_max / 700)
        if f0_method == "pm":
            f0 = (
                parselmouth.Sound(x, self.sr)
                .to_pitch_ac(
                    time_step=time_step / 1000,
                    voicing_threshold=0.6,
                    pitch_floor=f0_min,
                    pitch_ceiling=f0_max,
                )
                .selected_array["frequency"]
            )
            pad_size = (p_len - len(f0) + 1) // 2
            if pad_size > 0 or p_len - len(f0) - pad_size > 0:
                f0 = np.pad(
                    f0, [[pad_size, p_len - len(f0) - pad_size]], mode="constant"
                )
        elif f0_method == "rmvpe":
            if not hasattr(self, "model_rmvpe"):
                from infer.rmvpe import RMVPE

                rmvpe_root = os.environ.get("rmvpe_root", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets"))
                rmvpe_path = os.path.join(rmvpe_root, "rmvpe.pt")
                logger.info(f"Loading rmvpe model from {rmvpe_path}")
                self.model_rmvpe = RMVPE(
                    rmvpe_path,
                    is_half=self.is_half,
                    device=self.device,
                )
            f0 = self.model_rmvpe.infer_from_audio(x, thred=0.03)

            if "privateuseone" in str(self.device):  # clean ortruntime memory
                del self.model_rmvpe.model
                del self.model_rmvpe
                logger.info("Cleaning ortruntime memory")
        elif f0_method == "fcpe":
            if not hasattr(self, "model_fcpe"):
                from infer.fcpe import FCPEInfer

                logger.info("Loading fcpe model")
                self.model_fcpe = FCPEInfer(self.device)
            f0 = self.model_fcpe.infer(
                torch.from_numpy(x).unsqueeze(0).float(),
                sr=self.sr,
                decoder_mode="local_argmax",
                threshold=0.006,
            ).squeeze().detach().cpu().numpy()

        # Bridge only short pitch-tracker dropouts (<= 40ms) inside sung notes.
        # Real unvoiced frames (consonants, breaths) must stay at 0 so the NSF
        # generator uses noise excitation and `protect` can shield them;
        # interpolating across them makes "s"/"sh" buzz and breaths metallic.
        try:
            uv = f0 == 0
            if np.any(~uv) and np.any(uv):
                max_gap = 4
                idx = np.arange(len(f0))
                filled = np.interp(idx, idx[~uv], f0[~uv])
                diffs = np.diff(np.r_[0, uv.astype(np.int8), 0])
                for s, e in zip(np.where(diffs == 1)[0], np.where(diffs == -1)[0]):
                    if 0 < s and e < len(f0) and e - s <= max_gap:
                        f0[s:e] = filled[s:e]
        except Exception:
            traceback.print_exc()
        f0 *= pow(2, f0_up_key / 12)
        f0bak = f0.copy()
        f0_mel = 1127 * np.log(1 + f0 / 700)
        f0_mel[f0_mel > 0] = (f0_mel[f0_mel > 0] - f0_mel_min) * 254 / (
            f0_mel_max - f0_mel_min
        ) + 1
        f0_mel[f0_mel <= 1] = 1
        f0_mel[f0_mel > 255] = 255
        f0_coarse = np.rint(f0_mel).astype(np.int32)
        return f0_coarse, f0bak  # 1-0

    def apply_pitch_options(self, pitchf, p_len, f0_up_key, f0_method, options):
        """
        Correct the extracted F0 curve with the melody engine.

        options:
            mode: "scale" (snap to key), "guide" (follow a reference vocal) or "off"
            key: (tonic, mode) tuple, or None to auto-detect from the melody
            strength, retune_ms, steadiness, vibrato: see melody.correct_pitch
            guide_audio_path: reference vocal on the same timeline (mode "guide")
            guide_dtw: also time-map frames with DTW (if timing was not aligned)
        """
        import melody

        mode = options.get("mode", "scale")
        if mode == "off":
            return pitchf
        fps = self.sr / self.window
        key = options.get("key")
        strength = float(options.get("strength", 0.7))
        retune_ms = float(options.get("retune_ms", 40.0))

        if mode == "guide" and options.get("guide_audio_path"):
            from infer.audio import load_audio

            guide = load_audio(options["guide_audio_path"], 16000)
            guide = signal.filtfilt(bh, ah, guide)
            guide_pad = np.pad(guide, (self.t_pad, self.t_pad), mode="reflect")
            _, guide_f0 = self.get_f0(guide_pad, p_len, f0_up_key, f0_method)
            guide_f0 = guide_f0[:p_len]
            if len(guide_f0) < p_len:
                guide_f0 = np.pad(guide_f0, (0, p_len - len(guide_f0)))
            return melody.align_to_guide(
                pitchf, guide_f0, fps=fps, strength=strength, key=key,
                use_dtw=bool(options.get("guide_dtw", False)), retune_ms=retune_ms,
            )

        return melody.correct_pitch(
            pitchf, fps=fps, key=key, strength=strength, retune_ms=retune_ms,
            steadiness=float(options.get("steadiness", 0.5)),
            vibrato=float(options.get("vibrato", 0.0)),
        )

    def vc(
        self,
        model,
        net_g,
        sid,
        audio0,
        pitch,
        pitchf,
        times,
        index,
        index_vectors,
        index_rate,
        version,
        protect,
    ):
        feats = torch.from_numpy(audio0)
        if self.is_half:
            feats = feats.half()
        else:
            feats = feats.float()
        if feats.dim() == 2:  # double channels
            feats = feats.mean(-1)
        assert feats.dim() == 1, feats.dim()
        feats = feats.view(1, -1)
        padding_mask = torch.BoolTensor(feats.shape).to(self.device).fill_(False)

        t0 = ttime()
        with torch.no_grad():
            feats = extract_hubert_features(
                model,
                feats.to(self.device),
                version,
                padding_mask=padding_mask,
            )
        if protect < 0.5 and pitch is not None and pitchf is not None:
            feats0 = feats.clone()
        rate_arr = np.asarray(index_rate, dtype=np.float32)
        if (
            not isinstance(index, type(None))
            and not isinstance(index_vectors, type(None))
            and np.any(rate_arr != 0)
        ):
            npy = feats[0].cpu().numpy()
            if self.is_half:
                npy = npy.astype("float32")

            score, ix = index.search(npy, k=8)
            weight = np.square(1 / score)
            weight /= weight.sum(axis=1, keepdims=True)
            npy = np.sum(index_vectors[ix] * np.expand_dims(weight, axis=2), axis=1)

            if self.is_half:
                npy = npy.astype("float16")
            if rate_arr.ndim == 0:
                rate = float(rate_arr)
            else:
                # per-frame weights come at the pitch frame rate (100/s); features run at 50/s
                w = rate_arr[::2][: feats.shape[1]]
                if len(w) < feats.shape[1]:
                    w = np.pad(w, (0, feats.shape[1] - len(w)), mode="edge")
                rate = torch.from_numpy(w.astype(np.float32)).to(self.device).view(1, -1, 1).to(feats.dtype)
            feats = (
                torch.from_numpy(npy).unsqueeze(0).to(self.device) * rate
                + (1 - rate) * feats
            )

        feats = F.interpolate(feats.permute(0, 2, 1), scale_factor=2).permute(0, 2, 1)
        if protect < 0.5 and pitch is not None and pitchf is not None:
            feats0 = F.interpolate(feats0.permute(0, 2, 1), scale_factor=2).permute(
                0, 2, 1
            )
        t1 = ttime()
        p_len = audio0.shape[0] // self.window
        if feats.shape[1] < p_len:
            p_len = feats.shape[1]
            if pitch is not None and pitchf is not None:
                pitch = pitch[:, :p_len]
                pitchf = pitchf[:, :p_len]

        if protect < 0.5 and pitch is not None and pitchf is not None:
            pitchff = pitchf.clone()
            pitchff[pitchf > 0] = 1
            pitchff[pitchf < 1] = protect
            pitchff = pitchff.unsqueeze(-1)
            feats = feats * pitchff + feats0 * (1 - pitchff)
            feats = feats.to(feats0.dtype)
        p_len = torch.tensor([p_len], device=self.device).long()
        with torch.no_grad():
            hasp = pitch is not None and pitchf is not None
            if hasp:
                synthesized = run_cuda_graph(
                    net_g,
                    "rvc-synth-f0",
                    lambda phone, lengths, coarse, continuous, speaker: net_g.infer(
                        phone, lengths, coarse, continuous, speaker
                    )[0],
                    feats,
                    p_len,
                    pitch,
                    pitchf,
                    sid,
                )
            else:
                synthesized = run_cuda_graph(
                    net_g,
                    "rvc-synth-no-f0",
                    lambda phone, lengths, speaker: net_g.infer(
                        phone, lengths, speaker
                    )[0],
                    feats,
                    p_len,
                    sid,
                )
            audio1 = synthesized[0, 0].data.cpu().float().numpy()
            del hasp, synthesized
        del feats, p_len, padding_mask
        if torch.cuda.is_available() and not cuda_graph_enabled(self.device):
            torch.cuda.empty_cache()
        elif torch.backends.mps.is_available():
            try:
                torch.mps.empty_cache()
            except Exception:
                pass
        t2 = ttime()
        times[0] += t1 - t0
        times[2] += t2 - t1
        return audio1

    def pipeline(
        self,
        model,
        net_g,
        sid,
        audio,
        times,
        f0_up_key,
        f0_method,
        file_index,
        index_rate,
        if_f0,
        tgt_sr,
        resample_sr,
        rms_mix_rate,
        version,
        protect,
        singing_style=None,
        style_strength=0.85,
        pitch_options=None,
    ):
        if (
            file_index != ""
            and os.path.exists(file_index)
            and index_rate != 0
        ):
            try:
                faiss.omp_set_num_threads(1)
                index = faiss.read_index(file_index)
                index.nprobe = 1
                index_vectors = index.reconstruct_n(0, index.ntotal)
            except:
                traceback.print_exc()
                index = index_vectors = None
        else:
            index = index_vectors = None
        audio = signal.filtfilt(bh, ah, audio)
        audio_pad = np.pad(audio, (self.window // 2, self.window // 2), mode="reflect")
        opt_ts = []
        if audio_pad.shape[0] > self.t_max:
            audio_sum = np.zeros_like(audio)
            for i in range(self.window):
                audio_sum += np.abs(audio_pad[i : i - self.window])
            for t in range(self.t_center, audio.shape[0], self.t_center):
                opt_ts.append(
                    t
                    - self.t_query
                    + np.where(
                        audio_sum[t - self.t_query : t + self.t_query]
                        == audio_sum[t - self.t_query : t + self.t_query].min()
                    )[0][0]
                )
        s = 0
        audio_opt = []
        t = None
        t1 = ttime()
        audio_pad = np.pad(audio, (self.t_pad, self.t_pad), mode="reflect")
        p_len = audio_pad.shape[0] // self.window
        sid = torch.tensor(sid, device=self.device).unsqueeze(0).long()
        pitch, pitchf = None, None
        if if_f0 == 1:
            pitch, pitchf = self.get_f0(
                audio_pad,
                p_len,
                f0_up_key,
                f0_method,
            )
            pitch = pitch[:p_len]
            pitchf = pitchf[:p_len]
            from infer.vc.stylizer import coarse_f0_from_pitchf

            # Repair pitch-tracker mistakes (octave flips, spikes) before anything uses the curve;
            # glides, murkis and vibrato are kept as sung.
            sung_f0 = np.asarray(pitchf, dtype=np.float64).copy()
            clean_ref = None
            try:
                import melody
                # bridge up to 80 ms: soft and high notes otherwise break into voice cracks
                pitchf = melody.clean_f0(pitchf, fps=self.sr / self.window, smooth=0.3, bridge_s=0.08).astype(np.float64)
                pitch = coarse_f0_from_pitchf(pitchf)
                clean_ref = pitchf.copy()
            except Exception as e_clean:
                logger.warning(f"Pitch cleanup skipped: {e_clean}")

            # Melody engine: all pitch correction happens here on the F0 curve,
            # so the voice is synthesized exactly once (no PSOLA passes).
            if pitch_options:
                try:
                    pitchf = self.apply_pitch_options(pitchf, p_len, f0_up_key, f0_method, pitch_options)
                    pitch = coarse_f0_from_pitchf(pitchf)
                except Exception as e_pitch:
                    logger.warning(f"Pitch correction exception (using raw pitch): {e_pitch}", exc_info=True)

            # Held notes keep the original singer's vibrato (cleanup and tuning shrink it)
            if pitch_options and pitch_options.get("keep_vibrato", True):
                try:
                    import melody
                    pitchf = melody.restore_vibrato(pitchf, sung_f0, fps=self.sr / self.window,
                                                    clean_f0_ref=clean_ref).astype(np.float64)
                    pitch = coarse_f0_from_pitchf(pitchf)
                except Exception as e_vib:
                    logger.warning(f"Vibrato restore skipped: {e_vib}")

            # Approach C: Hybrid Pitch Contour & Phrasing Stylizer
            if singing_style and style_strength > 0.01:
                try:
                    from infer.vc.stylizer import stylize_pitch_contour
                    pitchf = stylize_pitch_contour(pitchf, singer=singing_style, strength=style_strength)
                    pitch = coarse_f0_from_pitchf(pitchf)
                except Exception as e_style:
                    logger.warning(f"Approach C Stylizer exception (using raw pitch): {e_style}")

            # Diatonic harmony voice (rendered as a separate pass by the caller)
            if pitch_options and pitch_options.get("harmony_degrees"):
                import melody
                pitchf = melody.harmony_f0(
                    pitchf, fps=self.sr / self.window,
                    key=pitch_options.get("key"),
                    degrees=int(pitch_options["harmony_degrees"]),
                )
                pitch = coarse_f0_from_pitchf(pitchf)

            pad_frames = self.t_pad // self.window
            self.last_f0 = np.asarray(pitchf[pad_frames: len(pitchf) - pad_frames], dtype=np.float32)
            pitchf = pitchf.astype(np.float32)
            if index is not None and float(index_rate) > 0 and (pitch_options or {}).get("adaptive_index", True):
                try:
                    index_rate = adaptive_index_rate(audio_pad, pitchf, float(index_rate), self.window,
                                                     self.sr / self.window)
                except Exception as e_ad:
                    logger.warning(f"Adaptive index rate skipped: {e_ad}")
            pitch = torch.tensor(pitch, device=self.device).unsqueeze(0).long()
            pitchf = torch.tensor(pitchf, device=self.device).unsqueeze(0).float()
        t2 = ttime()
        times[1] += t2 - t1
        for t in opt_ts:
            t = t // self.window * self.window
            if if_f0 == 1:
                audio_opt.append(
                    self.vc(
                        model,
                        net_g,
                        sid,
                        audio_pad[s : t + self.t_pad2],
                        pitch[:, s // self.window : (t + self.t_pad2) // self.window],
                        pitchf[:, s // self.window : (t + self.t_pad2) // self.window],
                        times,
                        index,
                        index_vectors,
                        _rate_slice(index_rate, s // self.window, (t + self.t_pad2) // self.window),
                        version,
                        protect,
                    )[self.t_pad_tgt : -self.t_pad_tgt]
                )
            else:
                audio_opt.append(
                    self.vc(
                        model,
                        net_g,
                        sid,
                        audio_pad[s : t + self.t_pad2],
                        None,
                        None,
                        times,
                        index,
                        index_vectors,
                        index_rate,
                        version,
                        protect,
                    )[self.t_pad_tgt : -self.t_pad_tgt]
                )
            s = t
        if if_f0 == 1:
            audio_opt.append(
                self.vc(
                    model,
                    net_g,
                    sid,
                    audio_pad[s:],
                    pitch[:, s // self.window :] if s != 0 else pitch,
                    pitchf[:, s // self.window :] if s != 0 else pitchf,
                    times,
                    index,
                    index_vectors,
                    _rate_slice(index_rate, s // self.window, None),
                    version,
                    protect,
                )[self.t_pad_tgt : -self.t_pad_tgt]
            )
        else:
            audio_opt.append(
                self.vc(
                    model,
                    net_g,
                    sid,
                    audio_pad[s:],
                    None,
                    None,
                    times,
                    index,
                    index_vectors,
                    index_rate,
                    version,
                    protect,
                )[self.t_pad_tgt : -self.t_pad_tgt]
            )
        audio_opt = np.concatenate(audio_opt)
        if rms_mix_rate != 1:
            audio_opt = change_rms(audio, 16000, audio_opt, tgt_sr, rms_mix_rate)
        if tgt_sr != resample_sr >= 16000:
            audio_opt = librosa.resample(
                audio_opt, orig_sr=tgt_sr, target_sr=resample_sr
            )
        audio_max = np.abs(audio_opt).max() / 0.99
        max_int16 = 32768
        if audio_max > 1:
            max_int16 /= audio_max
        audio_opt = (audio_opt * max_int16).astype(np.int16)
        del pitch, pitchf, sid
        if hasattr(self, "model_rmvpe"):
            try:
                del self.model_rmvpe
            except Exception:
                pass
        if torch.cuda.is_available() and not cuda_graph_enabled(self.device):
            torch.cuda.empty_cache()
        elif torch.backends.mps.is_available():
            try:
                torch.mps.empty_cache()
            except Exception:
                pass
        return audio_opt
