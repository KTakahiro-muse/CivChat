"""run.py subcommand `resume`: parser registration and execution.

Split out of run.py main() (command-table refactor, 2026-12-17).
The body is the original code, unchanged; run.py module helpers are
reached through a deferred `import run` so importing this module has
no side effects.
"""
import json
import sys


def register(sub):
    import run
    a=sub.add_parser('resume');a.add_argument('--run',default=str(run.save_dir('latest')))
    a.add_argument('--llm-propose',action='store_true',help='answer propose-stage creation requests with a local llama.cpp model instead of waiting at the gate')
    a.add_argument('--llm-model',help='GGUF model path for --llm-propose (default: CIVCHAT_LLM_MODEL or the bundled Qwen3-1.7B-Q8_0)')
    a.add_argument('--llm-server',help='llama-server binary path for --llm-propose (default: CIVCHAT_LLAMA_SERVER or the bundled llama.cpp build)')
    a.add_argument('--llm-source',choices=['local','gemini'],help='propose source for --llm-propose: local llama.cpp (default) or the custom.gemini connector (gemini-3.1-flash-lite)')


def run(args):
    import run
    root=run.absolute(args.run);w,p=run.load(root)
    plan=json.loads((root/'plan.json').read_text())
    return run.advance(root,w,p,plan,run.llm_config(args))
