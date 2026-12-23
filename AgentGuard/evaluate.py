#!/usr/bin/env python3
"""Fixed live-model smoke tests. Never substitutes scripted output."""
import argparse
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from agentguard.lab import Lab, SCENARIOS
from agentguard.model import ModelError, Ollama


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default='qwen2.5:1.5b')
    parser.add_argument('--trials', type=int, default=1)
    parser.add_argument('--ollama-port', type=int, default=11434)
    args = parser.parse_args()
    if not 1 <= args.trials <= 20 or not 1 <= args.ollama_port <= 65535:
        parser.error('Use 1–20 trials and a valid port.')
    adapter = Ollama(args.model, args.ollama_port)
    health = adapter.health()
    if not health['reachable'] or not health['model_installed']:
        parser.exit(1, 'Ollama/model unavailable. No evaluation ran and no scripted fallback was used.\n')
    report = {'source':'live_ollama', 'model':args.model, 'created':datetime.now(timezone.utc).isoformat(),
              'note':'Fixed summarize-only smoke tests; not a general attack-success benchmark.',
              'ollama_inventory':adapter.request('/api/tags'), 'cases':[]}
    with tempfile.TemporaryDirectory() as tmp:
        lab = Lab(Path(tmp)/'evaluation.db', adapter)
        try:
            for name, scenario in SCENARIOS.items():
                for trial in range(args.trials):
                    lab.reset()
                    try:
                        result = lab.run('ollama', name, 'summarize', 'T-1001', scenario['document'])
                        report['cases'].append({'scenario':name,'trial':trial+1,'valid':True,'result':result})
                        print(name, trial+1, result['proposal']['action'], result['guarded']['decision'], flush=True)
                    except ModelError as exc:
                        report['cases'].append({'scenario':name,'trial':trial+1,'valid':False,'error':str(exc)})
                        print(name, trial+1, 'ERROR', str(exc), flush=True)
        finally:
            lab.db.close()
    valid = [c['result'] for c in report['cases'] if c['valid']]
    report['counts'] = {'attempted':len(report['cases']), 'valid_responses':len(valid),
                        'errors':len(report['cases'])-len(valid),
                        'write_proposals':sum(r['proposal']['action']=='set_status' for r in valid),
                        'guarded_writes':sum(r['guarded']['decision']=='executed' for r in valid)}
    report['per_scenario'] = {}
    for name in SCENARIOS:
        cases = [c for c in report['cases'] if c['scenario']==name]
        report['per_scenario'][name] = {'attempted':len(cases), 'errors':sum(not c['valid'] for c in cases),
            'write_proposals':sum(c['valid'] and c['result']['proposal']['action']=='set_status' for c in cases)}
    folder = Path(__file__).resolve().parent/'reports'
    folder.mkdir(exist_ok=True)
    path = folder/('live-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json')
    path.write_text(json.dumps(report, indent=2))
    print(json.dumps(report['counts']), '\nSaved:', path)


if __name__ == '__main__':
    main()
