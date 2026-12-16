"""Optional local-LLM auto-answers for creation-gate candidate proposals.

Opt-in only (run.py advance/resume --llm-propose). When enabled, requests at
the propose stage of a creation gate are answered by a local llama.cpp model
and published through the ordinary batch-propose path
(batch_creation.propose), so engine validation, origin verification and
candidate freezing are exactly the usual ones. Compile-stage answers
(batch-answer), interpretation and generalization are never handled here;
they stay with the upper model / human. Without the flag nothing changes:
requests simply wait at the gate as before.

Configuration (CLI argument wins over environment, which wins over the
default):
  --llm-model / CIVCHAT_LLM_MODEL      GGUF model path
  --llm-server / CIVCHAT_LLAMA_SERVER  llama-server binary path
  CIVCHAT_LLM_PORT (default 18123), CIVCHAT_LLM_THREADS (default 2),
  CIVCHAT_LLM_CONTEXT (default 8192)

A missing model or server binary is a hard error with a clear message.
There is no silent fallback to an upper model: the flag either answers
locally or the run stops.
"""
import json, os, subprocess, sys, time, urllib.request
from pathlib import Path
import batch_creation, evolution
import innovation_selection as selection

DEFAULT_MODEL = Path('~/workspace/downloads/llama-cpp/Qwen3-1.7B-Q8_0.gguf').expanduser()
DEFAULT_SERVER = Path('~/workspace/downloads/llama-cpp/llama-bin/llama-b13304/llama-server').expanduser()
ATTEMPTS = 2

CAND_SCHEMA = {
    "type": "array", "minItems": 3, "maxItems": 3,
    "items": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "idea": {"type": "string"},
            "circumstances": {"type": "string"},
            "no_idea": {"type": "string"},
        },
    },
}


def resolve_config(model=None, server=None):
    """Resolve model/server paths and runtime knobs (argument > env > default)."""
    return dict(
        model=Path(model or os.environ.get('CIVCHAT_LLM_MODEL') or DEFAULT_MODEL).expanduser(),
        server=Path(server or os.environ.get('CIVCHAT_LLAMA_SERVER') or DEFAULT_SERVER).expanduser(),
        port=int(os.environ.get('CIVCHAT_LLM_PORT', '18123')),
        threads=int(os.environ.get('CIVCHAT_LLM_THREADS', '2')),
        context=int(os.environ.get('CIVCHAT_LLM_CONTEXT', '8192')),
    )


def check_available(cfg):
    """Fail fast and clearly when the local model or server is absent."""
    if not cfg['model'].is_file():
        raise ValueError(f"local LLM model not found: {cfg['model']} "
                         "(set --llm-model or CIVCHAT_LLM_MODEL, or drop --llm-propose)")
    if not cfg['server'].is_file():
        raise ValueError(f"llama-server not found: {cfg['server']} "
                         "(set --llm-server or CIVCHAT_LLAMA_SERVER, or drop --llm-propose)")


class Server:
    """One llama-server process, started on demand and always stopped."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.base = f"http://127.0.0.1:{cfg['port']}"
        self.proc = None

    def __enter__(self):
        cfg = self.cfg
        self.proc = subprocess.Popen(
            [str(cfg['server']), '-m', str(cfg['model']), '--port', str(cfg['port']),
             '-c', str(cfg['context']), '-t', str(cfg['threads']), '--log-disable'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self._wait_health()
        except BaseException:
            self.stop()
            raise
        return self

    def __exit__(self, *exc):
        self.stop()

    def stop(self):
        if self.proc is None:
            return
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()
        self.proc = None

    def _wait_health(self, timeout=180):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                raise ValueError(f"llama-server exited early (rc={self.proc.returncode}); "
                                 f"model={self.cfg['model']}")
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=2) as r:
                    if r.status == 200:
                        return
            except Exception:
                time.sleep(1)
        raise ValueError(f"llama-server did not become healthy on port {self.cfg['port']}")

    def chat(self, messages, schema=None, max_tokens=650, temperature=0.8):
        body = {"messages": messages, "max_tokens": max_tokens,
                "temperature": temperature,
                "chat_template_kwargs": {"enable_thinking": False}}
        if schema is not None:
            body["response_format"] = {"type": "json_schema",
                                       "json_schema": {"name": "out", "schema": schema, "strict": False}}
        req = urllib.request.Request(self.base + '/v1/chat/completions',
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            d = json.load(r)
        return d["choices"][0]["message"]["content"]


def summarize_material(m):
    kind = m.get("kind")
    v = m.get("value") or {}
    if not isinstance(v, dict):
        return f"- ({kind}) {v}"
    if kind == "belief":
        return f"- (belief) {v.get('claim', '')}"
    if kind == "contact":
        return f"- (contact) occupation:{v.get('occupation', '?')} relationship:{v.get('relationship', '?')}"
    if kind == "affect":
        ctx = v.get("context") or {}
        return (f"- (affect) emotion:{v.get('emotion', '')} intensity:{v.get('intensity', '')} "
                f"scene:{ctx.get('kind', '')}/{ctx.get('activity', '')} place:{v.get('location', '')}")
    if kind == "object":
        return f"- (object) {v.get('topic', '')}"
    if kind == "memory":
        return f"- (memory) period:{v.get('period', '')} activity:{v.get('activity', '')} reward:{v.get('reward', '')}"
    if kind == "life_memory":
        return (f"- (life_memory) period:{v.get('period', '')} kind:{v.get('kind', '')} "
                f"peer:{v.get('peer', '')} goal:{v.get('goal', '')}")
    return f"- ({kind}) {json.dumps(v, ensure_ascii=False)[:160]}"


def request_row(q):
    """The prompt input for one request, mirroring tools/emergence_batch/dump_requests.py."""
    v = q['view']
    top = lambda d, n=5: {k: round(x, 2) for k, x in sorted(d.items(), key=lambda t: -t[1])[:n]}
    return dict(id=q['id'], name=v['name'], age=v.get('age'), job=v.get('occupation'),
                loc=v['location'], cash=v['cash'], goal=v.get('life', {}).get('goal'),
                skills=top(v.get('skills', {}), 4),
                engine_materials=v['engine_materials']['items'],
                instructions=selection.PROPOSE)


def propose_prompt(row):
    mats = "\n".join(summarize_material(m) for m in row.get("engine_materials", []))
    prof = (f"name:{row.get('name')} age:{row.get('age')} job:{row.get('job')} loc:{row.get('loc')} "
            f"cash:{row.get('cash')} goal:{row.get('goal')}")
    skills = row.get("skills") or {}
    if skills:
        prof += " skills:" + ",".join(f"{k}={v}" for k, v in skills.items())
    template = """You are a resident living in a future-mining civilization simulation. Think of ideas as this person.

[Person] __PROF__

[Materials randomly drawn from this person's experience and knowledge]
__MATS__

[Instructions] __INSTR__

Starting from the accidental combination of the materials, list exactly 3 idea candidates this person might come up with, in Japanese.
The first candidate must be the one the person is most likely to try. The other two are exploratory; do not rank them by quality.
Trivial ideas, ideas likely to fail, and having no idea are all acceptable. A no-idea candidate must have the form {"no_idea": "reason"}.
Do not decide implementation rules or success/failure yet.

Output only a JSON array of this form (no commentary):
[{"name": "short name of the idea", "idea": "what the idea is", "circumstances": "the situation or trigger that led to it"}, ...]
Write the field VALUES in Japanese."""
    user = (template.replace("__PROF__", prof)
                    .replace("__MATS__", mats)
                    .replace("__INSTR__", row.get("instructions", "")))
    return [{"role": "user", "content": user}]


def targets(w):
    """Split the gate's selection-enabled pending requests into (todo, frozen).

    todo:   propose-stage requests (no candidate selection yet) to generate for.
    frozen: {id: candidates} for requests whose selection is already frozen;
            batch_creation.propose requires them to be resubmitted unchanged.
    """
    todo, frozen = [], {}
    for q in w['requests']:
        if q['status'] not in ('pending', 'ready_semantic') or not selection.active(q):
            continue
        if selection.selected(q):
            frozen[q['id']] = q['candidate_selection']['candidates']
        else:
            todo.append(q)
    return todo, frozen


def fallback_rows(err):
    """Distinct no-idea rows, so a failed generation never blocks the batch."""
    return [{"no_idea": f"generation failed ({err}); no idea came together from the materials"},
            {"no_idea": f"generation failed ({err}); decided to watch and wait this season"},
            {"no_idea": f"generation failed ({err}); prioritized other errands"}]


def generate(server, row):
    """Generate and engine-validate 3 candidates; None after ATTEMPTS failures."""
    for _ in range(ATTEMPTS):
        try:
            rows = json.loads(server.chat(propose_prompt(row), schema=CAND_SCHEMA))
            selection.validate_candidates(rows)
            return rows
        except Exception:
            continue
    return None


def auto_propose(root, w, p, cfg):
    """Answer every propose-stage request at the current creation gate locally.

    Returns dict(result, stats, model) after publishing through
    batch_creation.propose, or None when there is nothing this flag may
    answer (no current gate, an outstanding implementation, or no
    propose-stage requests) — in which case the world is left untouched.
    """
    if not w.get('request') or evolution.outstanding(w):
        return None
    todo, frozen = targets(w)
    if not todo:
        return None
    check_available(cfg)
    stats = []
    generated = {}
    with Server(cfg) as server:
        for q in todo:
            t0 = time.time()
            rows = generate(server, request_row(q))
            fallback = rows is None
            if fallback:
                rows = fallback_rows('no valid candidates from the local model')
            generated[q['id']] = rows
            stats.append(dict(id=q['id'], seconds=round(time.time() - t0, 2), fallback=fallback))
            print(f"llm-propose {q['id']}: {stats[-1]['seconds']}s "
                  f"{'FALLBACK' if fallback else 'ok'}", file=sys.stderr, flush=True)
    result = batch_creation.propose(root, w, p, frozen | generated)
    return dict(result=result, stats=stats, model=cfg['model'].name)
