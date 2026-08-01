# NSCC ASPIRE 2A — access & setup checklist (NTU)

The GPU compute for this project. ASPIRE 2A has Nvidia A100 40GB GPU nodes (the `ai` queue).
Use it for real Qwen inference/training; use laptop / HuggingFace for small models, the CCDSIT
VM as a small-model backup.

Portal: https://user.nscc.sg/saml/  ·  Quickstart guide:
https://help.nscc.sg/wp-content/uploads/2024/05/ASPIRE2A-General-Quickstart-Guide.pdf

## Access chain (do in order)

- [ ] **1. Log into the NSCC user portal** — https://user.nscc.sg/saml/ (NTU SSO). Confirms the account exists / is provisioned.
- [ ] **2. Enrol in DUO 2FA** (mobile app) — mandatory before any connection. You get an enrolment email from DUO.
- [ ] **3. Request the NTU jumphost** — email `hpcsupport@ntu.edu.sg` (draft below). NTU users cannot SSH in directly; access is via the NTU jumphost to `aspire2antu.nscc.sg`.
- [ ] **4. SSH in** — `ssh -Y <userid>@aspire2antu.nscc.sg` (from campus, or via the jumphost from off-campus).
- [ ] **5. Confirm project/quota** — on the login node run `myprojects`, `myquota`, `myusage`.

## Key facts

- **Login node (NTU):** `aspire2antu.nscc.sg` · Off-campus needs the NTU jumphost.
- **OS/env:** RHEL 8, Cray environment loaded by default. `module av` lists modules; `module load miniforge3` gives conda.
- **Never run compute on the login node.** Submit PBS jobs to the scheduler with `qsub`.
- **Queues:** `normal` (CPU + GPU) and `ai` (AI workloads, fast local NVMe at `/raid`; **must request `ai` access during project submission**).
- **GPU ratio (enforced):** every 1 GPU → 16 CPUs + 110 GB RAM.
- **Storage:** `/home` = 50 GB · `/scratch` = 100 TB · project dir `/home/project/<Project ID>/` for shared data. Check with `myquota`.

## First GPU job template (edit and `qsub` it)

```bash
#!/bin/bash
#PBS -N qwen-smoketest
#PBS -l select=1:ncpus=16:mem=110gb:ngpus=1
#PBS -l walltime=01:00:00
#PBS -q ai
#PBS -P <YOUR_PROJECT_ID>
#PBS -j oe
#PBS -o qwen-smoketest.log

module load miniforge3
conda activate vasp            # your env (create once: conda create -n vasp python=3.11)
cd $PBS_O_WORKDIR
python -c "import torch; print('CUDA available:', torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

Submit with `qsub thisfile.pbs` · check status with `qstat -u $USER` · results land in `qwen-smoketest.log`.

## One-time Python/ML environment (run on login node, then use in jobs)

```bash
module load miniforge3
conda create -n vasp python=3.11 -y
conda activate vasp
pip install torch transformers accelerate
```

## Draft: NTU jumphost request email

> **To:** hpcsupport@ntu.edu.sg
> **Subject:** ASPIRE 2A: Request for NTU Jumphost Access
>
> Dear HPC Support,
>
> I am an NTU undergraduate (Computer Science) working on a URECA research project under the
> supervision of Prof. Anupam Chattopadhyay and Lim Yan Rui. I would like to request NTU
> jumphost access to reach the NSCC ASPIRE 2A login node (`aspire2antu.nscc.sg`) for my
> project's GPU compute (model inference and training).
>
> My details:
> - Name (as per matric card): Dave Vedavit Amit
> - Matriculation number: <fill in>
> - NTU email: dave0015@e.ntu.edu.sg
> - NSCC user ID / project ID (if assigned): <fill in, or note "pending via Lim Yan Rui">
> - Supervisor: Lim Yan Rui (limy0372@e.ntu.edu.sg), Anupam Chattopadhyay (anupam@ntu.edu.sg)
>
> Thank you very much.
>
> Best regards,
> Dave Vedavit Amit
