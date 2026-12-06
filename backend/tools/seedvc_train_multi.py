"""
Seed-VC fine-tuning on several GPUs (launched by seedvc_voice.py with torch.distributed.run).

Seed-VC's own train.py works on one GPU. This runs its Trainer unchanged in one process per
GPU and adds what data-parallel training needs:
  - each process gets its own share of the clips (DistributedSampler);
  - after every backward pass the gradients are averaged across GPUs before clipping and the
    optimizer step, so all copies of the model stay identical;
  - only the first process prints progress and writes checkpoints / the final model.

Checkpoints are the same files train.py writes, so a run started on one GPU continues here
(and the other way round). Run from the Seed-VC folder with train.py's arguments:

    python -m torch.distributed.run --nproc_per_node 2 seedvc_train_multi.py --config ... --max-steps ...
"""

import argparse
import builtins
import os
import sys

import torch
import torch.distributed as dist


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=str, required=True)
    parser.add_argument("--pretrained-ckpt", type=str, default=None)
    parser.add_argument("--dataset-dir", type=str, required=True)
    parser.add_argument("--run-name", type=str, required=True)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--max-steps", type=int, default=1000)
    parser.add_argument("--max-epochs", type=int, default=1000)
    parser.add_argument("--save-every", type=int, default=500)
    parser.add_argument("--num-workers", type=int, default=0)
    args = parser.parse_args()

    dist.init_process_group(backend="nccl" if torch.cuda.is_available() else "gloo")
    rank, world = dist.get_rank(), dist.get_world_size()
    local = int(os.environ.get("LOCAL_RANK", rank))
    if torch.cuda.is_available():
        torch.cuda.set_device(local)
    device = f"cuda:{local}" if torch.cuda.is_available() else "cpu"

    sys.path.insert(0, os.getcwd())
    import train as sv_train

    # every process reads a different share of the clips
    trainer = sv_train.Trainer(
        config_path=args.config, pretrained_ckpt_path=args.pretrained_ckpt, data_dir=args.dataset_dir,
        run_name=args.run_name, batch_size=args.batch_size, num_workers=args.num_workers,
        steps=args.max_steps, save_interval=args.save_every, max_epochs=args.max_epochs, device=device,
    )
    if rank != 0:
        # Only the first process talks and writes checkpoints. This is set up AFTER the models are
        # loaded: loading (Hugging Face downloads, caches, lock files) needs normal file access.
        trainer.save_interval = 10 ** 12                 # never reaches the "save checkpoint" branch
        builtins.print = lambda *a, **k: None
        torch.save = lambda *a, **k: None                # the final model is written by process 0

    old = trainer.train_dataloader
    sampler = torch.utils.data.distributed.DistributedSampler(old.dataset, num_replicas=world, rank=rank, shuffle=True)
    trainer.train_dataloader = torch.utils.data.DataLoader(
        old.dataset, batch_size=old.batch_size, sampler=sampler, num_workers=args.num_workers,
        collate_fn=old.collate_fn, drop_last=True,
    )

    # average the gradients once per step, right after backward (= before train.py clips them)
    params = [p for key in trainer.model for p in trainer.model[key].parameters()]
    state = {"synced": True}
    real_clip = torch.nn.utils.clip_grad_norm_

    def clip_after_sync(parameters, *a, **k):
        if not state["synced"]:
            grads = [p.grad for p in params if p.grad is not None]
            for i in range(0, len(grads), 64):           # small groups: little extra GPU memory
                group = grads[i:i + 64]
                flat = torch.cat([g.reshape(-1) for g in group])
                dist.all_reduce(flat)
                flat /= world
                pos = 0
                for g in group:
                    n = g.numel()
                    g.copy_(flat[pos:pos + n].view_as(g))
                    pos += n
            state["synced"] = True
        return real_clip(parameters, *a, **k)

    torch.nn.utils.clip_grad_norm_ = clip_after_sync
    real_step = trainer.train_one_step

    def step_with_sync(batch):
        state["synced"] = False
        return real_step(batch)

    trainer.train_one_step = step_with_sync

    real_epoch = trainer.train_one_epoch

    def epoch_with_shuffle():
        sampler.set_epoch(trainer.epoch)
        return real_epoch()

    trainer.train_one_epoch = epoch_with_shuffle
    print(f"Training on {world} GPUs (each step uses {world}x the clips of one GPU)", flush=True)
    trainer.train()
    dist.barrier()
    dist.destroy_process_group()


if __name__ == "__main__":
    try:
        from torch.distributed.elastic.multiprocessing.errors import record
        main = record(main)                               # the real error of a failed GPU ends up in the log
    except Exception:
        pass
    main()
