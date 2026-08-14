# URECA — Project So Far (plain-language summary)

A running summary I can re-read anytime. Written in plain words, not jargon.

---

## What my project is about (in one breath)

Teaching an AI agent to **know when to stop** — stop asking questions or stop thinking — at the *right* moment. Not so early that it answers with missing information, not so late that it wastes effort and gets confused. The catch I care about most: an AI can feel *confident and still be wrong*, so I don't want it to stop just because it feels sure.

**Project title:** Verifier-Calibrated Process-Value Stopping for LLM Agents.

## My research question & hypothesis

- **RQ1 (value):** Can estimating "is one more step actually worth it?" make better stop decisions than stopping on confidence or on output stability?
- **RQ2 (the novel bit — verifier):** Does adding an **outside fact-checker** that must approve before the AI stops cut down on confident-but-wrong stops — especially on new kinds of tasks?
- **Hypothesis:** estimating the value of one more step beats stopping on confidence — less wasted compute, same or better accuracy. Adding the outside checker helps even more.

## What I've done so far

1. **Filled the CCDSIT VM request form** (a small backup computer for tiny models). Submitted separately.
2. **Made a GitHub repo** (`verifiable-stopping`) — my project's home online, with version history.
3. **Built a first working demo (a "testbed").** It compares five "when to stop" strategies on pretend tasks where I secretly know the right stopping point, and scores each on accuracy vs. effort. Result: stopping on *confidence* wastes effort; stopping on *"is the next step worth it?"* works much better. It runs on my laptop — no big computer needed yet. (Think flight simulator before the real plane.)
4. **Learned Git from scratch and pushed my code online** — every change is now saved and shareable.
5. **Set up my supercomputer account (NSCC ASPIRE 2A)** — the big GPU computer that will run the real AI later. Account + login key + password done. (The painful part.)
6. **Sharpened my project's framing** — kept the "outside fact-checker" (verifier) as my headline novelty, since that's the part no one else has done.
7. **Studied the foundational paper** "Let's Verify Step by Step" in depth, and started the next one, "CaRT," which is specifically about teaching AIs when to stop.

## Where things stand (what's pending)

- **NSCC supercomputer:** account, login key, password = done. Still need: enrol in the DUO phone app (when the email arrives), sort out "jumphost" access (**ask Lim first** — might be his job, not mine), and get a project + GPU allocation (**Lim is arranging this**). Can't run the real AI until the GPU allocation exists.
- **Repo:** a couple of recent changes still need to be saved online (`git add -A && git commit -m "..." && git push`).
- **Add Lim to the repo:** need his GitHub username, then invite him as a collaborator.

## What's next (the plan)

1. Finish learning **CaRT** (how it teaches an AI to stop — the clever part).
2. Read **AgentPRM** (how to score "is the next step valuable?").
3. Build the real **value estimator** (replaces the pretend one in my demo).
4. Build the **fact-checker (verifier)** using a knowledge graph.
5. Combine them into the full stopping system and run real experiments.

## Where my stuff lives

- **Code repo:** `~/Documents/URECA/verifiable-stopping/` (also online at github.com/Vedavitdave/verifiable-stopping)
- **Detailed study notes:** `~/Documents/URECA/URECA_Research_Notes.docx` (the "must-know" ideas, updated as I learn)
- **Reading + build roadmap:** `~/Documents/URECA/ROADMAP_reading_and_build.md`
- **Supercomputer setup guide:** `verifiable-stopping/notes/nscc_aspire2a_setup.md`

## People

- **Supervisors:** Prof. Anupam Chattopadhyay, Lim Yan Rui.
- **TA:** Lim Yan Rui (asked for the GitHub repo; arranging GPU access).
- **Advisor (informal):** cousin Rushit Dave, AI prof at Wisconsin (gave a draft plan — I've adapted it, kept the verifier as my headline).
