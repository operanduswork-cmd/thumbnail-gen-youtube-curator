"""Wrapper to deploy Modal app with UTF-8 encoding on Windows."""
import os, sys, subprocess

os.environ['PYTHONIOENCODING'] = 'utf-8'
os.environ['PYTHONUTF8'] = '1'

r = subprocess.run(
    [sys.executable, '-m', 'modal', 'deploy', 'app.py'],
    capture_output=True,
    encoding='utf-8',
    errors='replace',
)

# Write output to file to avoid console encoding issues
with open('_deploy_output.txt', 'w', encoding='utf-8') as f:
    f.write(r.stdout)
    f.write('\n--- STDERR ---\n')
    f.write(r.stderr)

# Print safe ASCII summary
lines = r.stdout.split('\n')
for line in lines:
    try:
        print(line.encode('ascii', errors='replace').decode('ascii'))
    except:
        print('[non-ascii line]')

sys.exit(r.returncode)
