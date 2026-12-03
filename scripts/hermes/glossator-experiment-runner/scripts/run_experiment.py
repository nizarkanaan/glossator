"""Run one user-approved offline experiment and return a Glossator v1 run record.

Used by the optional Hermes Agent skill (or directly from a terminal) in a
researcher-owned experiment workspace. Glossator's literature agents stay
read-only; this script runs only after separate user approval in the workspace.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys


SCHEMA = 'glossator.experiment-run.v1'
SKILL_NAME = 'glossator-experiment-runner'
SKILL_VERSION = '1.0.0'
MAX_LOG_CHARS = 65536


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def _rel(path: Path, workspace: Path) -> str:
    try:
        return str(path.resolve().relative_to(workspace.resolve()))
    except ValueError:
        return path.name


def _file_provenance(path: Path, workspace: Path, label: str) -> str:
    if not path.is_file():
        return '%s (missing)' % _rel(path, workspace)
    return '%s (SHA-256 %s)' % (_rel(path, workspace), _sha256(path))


def _skill_provenance(runner_label: str) -> str:
    skill_md = Path(__file__).resolve().parent.parent / 'SKILL.md'
    digest = _sha256(skill_md) if skill_md.is_file() else 'unknown'
    parts = ['Python %s' % platform.python_version(),
             'skill %s@%s (SHA-256 %s)' % (SKILL_NAME, SKILL_VERSION, digest)]
    if runner_label.strip():
        parts.append('runner %s' % runner_label.strip())
    return '; '.join(parts)


def _write_record(output_path: Path, packet: dict) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(packet, indent=2, ensure_ascii=False, allow_nan=False) + '\n',
                           encoding='utf-8')


def _fail_record(packet: dict, run_dir: Path, workspace: Path, *,
                 summary: str, detail: str, data_prov: str, code_prov: str, settings_prov: str) -> dict:
    log_path = run_dir / 'failure.log'
    log_path.write_text(detail[:MAX_LOG_CHARS], encoding='utf-8')
    rel_log = _rel(log_path, workspace)
    updated = dict(packet)
    updated['run'] = {
        'id': packet['run']['id'],
        'status': 'failed',
        'summary': summary,
        'data': data_prov,
        'code': code_prov,
        'settings': settings_prov,
        'outputs': [rel_log],
        'measurements': [],
    }
    return updated


def run_experiment(planned_path: Path, workspace: Path, script_path: Path,
                   data_path: Path, settings_path: Path, output_path: Path,
                   *, runner_label: str = '', timeout: int = 120) -> dict:
    packet = json.loads(planned_path.read_text(encoding='utf-8'))
    if packet.get('schema') != SCHEMA or not isinstance(packet.get('run'), dict):
        raise ValueError('Expected a glossator.experiment-run.v1 planned run file.')
    if packet['run'].get('status') != 'planned':
        raise ValueError('Export a fresh planned run file for each attempt (status must be "planned").')
    run_id = packet['run']['id']
    run_dir = workspace / 'runs' / run_id
    if run_dir.exists():
        raise ValueError('Run directory already exists (%s). Export a new run file for a retry.' % run_dir)
    run_dir.mkdir(parents=True, exist_ok=False)

    skill_prov = _skill_provenance(runner_label)
    data_prov = _file_provenance(data_path, workspace, 'data')
    code_prov = '%s; %s' % (_file_provenance(script_path, workspace, 'code'), skill_prov)
    settings_prov = _file_provenance(settings_path, workspace, 'settings')

    # Fail cleanly with a diagnosable log if any required input is missing.
    missing = [label for label, p in (('script', script_path), ('data', data_path), ('settings', settings_path))
               if not p.is_file()]
    if missing:
        summary = 'Execution stopped before running: missing required %s file.' % ', '.join(missing)
        detail = 'Missing files:\n' + '\n'.join(
            f'- {label}: {p}' for label, p in (('script', script_path), ('data', data_path), ('settings', settings_path))
            if not p.is_file()
        ) + '\n'
        result = _fail_record(packet, run_dir, workspace, summary=summary, detail=detail,
                              data_prov=data_prov, code_prov=code_prov, settings_prov=settings_prov)
        _write_record(output_path, result)
        return result

    planned_copy = run_dir / 'planned-run.json'
    planned_copy.write_text(planned_path.read_text(encoding='utf-8'), encoding='utf-8')
    cmd = [sys.executable, str(script_path.resolve()),
           '--run-dir', str(run_dir.resolve()),
           '--data', str(data_path.resolve()),
           '--settings', str(settings_path.resolve()),
           '--protocol', str(planned_copy.resolve())]
    try:
        proc = subprocess.run(cmd, cwd=str(workspace.resolve()), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        summary = 'Experiment timed out after %d seconds.' % timeout
        detail = f'Command timed out after {timeout}s.\nSTDOUT:\n{exc.stdout or ""}\nSTDERR:\n{exc.stderr or ""}\n'
        result = _fail_record(packet, run_dir, workspace, summary=summary, detail=detail,
                              data_prov=data_prov, code_prov=code_prov, settings_prov=settings_prov)
        _write_record(output_path, result)
        return result

    if proc.returncode != 0:
        first_err = next((line.strip() for line in (proc.stderr or '').splitlines() if line.strip()),
                         'exit status %d' % proc.returncode)
        summary = 'Experiment script failed (exit %d): %s' % (proc.returncode, first_err[:300])
        detail = f'Exit code: {proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n'
        result = _fail_record(packet, run_dir, workspace, summary=summary, detail=detail,
                              data_prov=data_prov, code_prov=code_prov, settings_prov=settings_prov)
        _write_record(output_path, result)
        return result

    result_file = run_dir / 'result.json'
    try:
        payload = json.loads(result_file.read_text(encoding='utf-8'))
        summary = payload['summary']
        outputs = payload['outputs']
        measurements = payload['measurements']
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError('result.json requires a nonempty summary.')
        if not isinstance(outputs, list) or not isinstance(measurements, list) or not measurements:
            raise ValueError('result.json requires outputs and at least one measurement.')
        for ref in outputs:
            rel_file = ref.partition('#')[0]
            if not (workspace / rel_file).is_file():
                raise ValueError('Declared output file does not exist: %s' % rel_file)
        for item in measurements:
            if item.get('output') not in outputs:
                raise ValueError('Measurement output %r is not listed in outputs.' % (item.get('output'),))
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        summary = 'Experiment finished with invalid result.json: %s' % exc
        detail = f'Invalid result.json: {exc}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}\n'
        result = _fail_record(packet, run_dir, workspace, summary=summary, detail=detail,
                              data_prov=data_prov, code_prov=code_prov, settings_prov=settings_prov)
        _write_record(output_path, result)
        return result

    updated = dict(packet)
    updated['run'] = {
        'id': run_id,
        'status': 'completed',
        'summary': summary,
        'data': data_prov,
        'code': code_prov,
        'settings': settings_prov,
        'outputs': outputs,
        'measurements': measurements,
    }
    _write_record(output_path, updated)
    return updated


def main() -> None:
    parser = argparse.ArgumentParser(description='Execute a user-approved offline experiment for Glossator.')
    parser.add_argument('--planned', required=True, type=Path)
    parser.add_argument('--workspace', required=True, type=Path)
    parser.add_argument('--script', required=True, type=Path)
    parser.add_argument('--data', required=True, type=Path)
    parser.add_argument('--settings', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--runner-label', default='')
    parser.add_argument('--timeout', type=int, default=120)
    args = parser.parse_args()
    record = run_experiment(
        args.planned, args.workspace, args.script, args.data, args.settings, args.output,
        runner_label=args.runner_label, timeout=args.timeout,
    )
    print('STATUS=%s OUTPUT=%s' % (record['run']['status'], args.output))


if __name__ == '__main__':
    main()
