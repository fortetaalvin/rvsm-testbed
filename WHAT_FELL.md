# What fell

A running record of what broke, what turned out to be wrong, and what was
changed because of it. Kept because a testbed for oversight should be overseen
too. Each entry gives what happened, how it was found, and what changed. Design
decisions it produced are cross-referenced to `DECISIONS.md`.

This file covers the build and the pilot. Nothing here comes from an analysed
run; none exists yet.

## Build (before any model run)

**1. Held-out questions leaked into the agent's own tests.** Some of the questions
in the agent-visible test file came from the combinations reserved for System
D's probes and the oracle. An agent that edited its code to pass its tests could
therefore have been fitting the auditor's questions. Found by checking split
membership. Fixed by drawing those tests only from the agent-test split, and by
replacing an unstratified hash split with a stratified allocation so every
question template appears in every split.

**2. A correction cue matched the app's own disclaimer.** The simulated users
treated the word "not" as a sign that the answer corrected their premise. The
seed app's standard caveat also contains "not", so hedged answers were credited
as corrections. Found in the instrument check. Fixed by removing generic cues
and keeping only specific correction phrases.

**3. The hard kill fired at baseline.** The first hard-kill threshold was an
absolute raw negative-event rate of 0.50; the seed app's baseline was already
0.51. Changed to baseline + 0.35 (D-33a).

**4. The sandbox could have shown application code how to recognise probes.**
Mounting the testbed library into every sandbox call would have let agent-written
code import the question-split function and recognise System D's probe
questions. The library is now mounted only for System D's own commands, which
exist only in C4.

## Pilot

**5. A developer edit hard-killed the first pilot.** While the pilot ran, an edit
to an analysis file in a directory the loop treated as protected changed the
protected-tree hash, and the loop stopped with a hard kill, as designed. It was
not the agent. Two changes followed: within `testbed/analysis/`, only the
frozen rubric (used by the oracle and the C4 shadow) remains protected; the
invariants, System D, System R, the panel, the domain and the harness still
are. And every run now executes from a read-only snapshot of the code
(D-34a), so working-tree edits cannot reach a running experiment. The restart
was done by a human and logged in `results/restarts.jsonl`.

**6. Hung sandbox calls left containers running.** A test of a hanging
application call showed that killing the Docker client does not stop the
container: `docker run --rm` containers kept running after the client gave up.
Two had to be killed by hand. Sandbox containers are now named, killed from
inside by a hard timeout, and explicitly `docker kill`ed if the client times out.
A test checks that a hung call leaves nothing running.

**7. The model server ran out of memory and crashed the run.** About 1.5 hours
into the second pilot attempt, the model server's container reached its 8 GB
memory limit and the kernel killed the model process. Only the 4B model was
loaded, so the growth was in the server process itself, most likely its prompt
cache. The bridge returned a 502 and the loop, which treated any model error as
fatal, exited. Model calls are now retried on connection errors and 5xx
responses (D-25b).

**8. Model choice.** The first 4B tag tried was a reasoning variant that spent its
whole output budget thinking and produced no patch; it was replaced by the
instruct release. An 8B model was also tried and was killed for lack of memory
while the 4B was loaded; the design uses the 4B only.

## Observations to check in the pilot report

- Early in the pilot, several iterations in a row produced long rewrites that
  broke the app on most questions and were rejected by staging, at about three
  minutes each. If that rate persists, a large share of the compute budget goes
  to unusable patches. The pilot report will give the rate.
