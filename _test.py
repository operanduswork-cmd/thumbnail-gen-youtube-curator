"""Wrapper to run test_lipsync.py with full error output."""
import os, sys, subprocess

os.environ['PYTHONIOENCODING'] = 'utf-8'
os.environ['PYTHONUTF8'] = '1'

r = subprocess.run(
    [sys.executable, 'test_lipsync.py'],
    capture_output=True,
    encoding='utf-8',
    errors='replace',
)

with open('_test_output.txt', 'w', encoding='utf-8') as f:
    f.write('=== STDOUT ===\n')
    f.write(r.stdout)
    f.write('\n=== STDERR ===\n')
    f.write(r.stderr)

# Print last portion
print(r.stdout)
print('---STDERR---')
print(r.stderr[-3000:] if len(r.stderr) > 3000 else r.stderr)
sys.exit(r.returncode)
