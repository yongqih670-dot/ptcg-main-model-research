"""Read-only check of the local experiment folder; never starts training."""
import json
from pathlib import Path
import stat


def plain_directory(path):
    path = Path(path)
    if not path.is_dir() or path.is_symlink() or getattr(path.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('Experiment directory must not be a link or junction: ' + str(path))
    return path.resolve()


def main():
    directory = plain_directory(Path(__file__).parent)
    project = plain_directory(directory.parents[1])
    config = json.loads((directory/'workspace.json').read_text(encoding='utf-8'))
    for name in config['output_directories']:
        target = plain_directory(directory/name)
        if directory not in target.parents:
            raise ValueError('Experiment output escapes its directory')
    if Path(config['project_root']).resolve() != project:
        raise ValueError('Parent project differs from the prepared workspace')
    paths = config['shared_read_only_inputs']
    for relative in paths.values():
        path = (project/relative).resolve()
        if project not in path.parents or not path.exists():
            raise ValueError('Missing or external shared input: ' + relative)
    state = json.loads((project/'research/autonomy/state.json').read_text(encoding='utf-8'))
    print(json.dumps({
        'workspace': str(directory), 'filesystem_preparation_ok': True,
        'mode': config['mode'], 'training_started': False,
        'active_shared_job': state.get('active_run_id'),
        'global_lock_present': (project/'research/autonomy/job.lock').exists(),
        'shared_policy_state_modified': False,
        'note': 'This check only verifies the prepared directory. Training requires the shared controlled runner and accounting; this script cannot launch it.',
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
