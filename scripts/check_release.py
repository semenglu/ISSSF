"""Validate the controlled teaching release without network or database access."""
from pathlib import Path
import ast, hashlib, json, xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent.parent
manifest=json.loads((ROOT/'maintenance/release-manifest.json').read_text(encoding='utf-8'))
for name,digest in manifest['files'].items():
    target=(ROOT/name).resolve()
    assert ROOT in target.parents, name
    assert hashlib.sha256(target.read_bytes().replace(b'\r\n',b'\n')).hexdigest()==digest, name
for name in manifest['files']:
    if name.endswith('.py'):ast.parse((ROOT/name).read_text(encoding='utf-8'),filename=name)
for n,expected in ((1,15),(2,18),(3,23)):
    s=ET.parse(ROOT/f'maintenance/results/iteration-{n}.xml').find('.//testsuite')
    assert int(s.get('tests'))==expected and s.get('failures')=='0' and s.get('errors')=='0'
for name in ('app/search.py','requirements.txt','tests/test_maintenance.py','compose.yaml','maintenance/results/iteration-3.xml','maintenance/PLAN.md','maintenance/USER_GUIDE.md'):
    assert name in manifest['files'],name
requests=json.loads((ROOT/'maintenance/requests.json').read_text(encoding='utf-8'))['requests']
assert [r['iteration'] for r in requests]==['V1.0','V2.0','V3.0']
print(f"Release validated: {len(manifest['files'])} SHA-256 hashes; test reports 15/18/23; Python syntax and required categories OK")
