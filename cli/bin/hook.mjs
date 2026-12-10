import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

const HOOK = `#!/bin/sh
# Preflight managed hook
preflight check
`;

function git(args) {
    return spawnSync('git', args, {
        encoding: 'utf8',
        windowsHide: true,
        timeout: 5000
    });
}

export function manageHook(action) {
    const custom = git([
        'config', '--get', 'core.hooksPath'
    ]);

    if (custom.status !== 1) {
        throw new Error(
            'Custom hooks path or Git config error.'
        );
    }

    const result = git([
        'rev-parse',
        '--path-format=absolute',
        '--git-path',
        'hooks/pre-commit'
    ]);

    if (result.status !== 0) {
        throw new Error('Not a valid Git repository');
    }

    const hookPath = result.stdout.trim();

    if (action === 'install') {
        fs.mkdirSync(path.dirname(hookPath), {
            recursive: true
        });

        fs.writeFileSync(hookPath, HOOK, {
            flag: 'wx',
            mode: 0o755
        });

        console.log('Preflight hook installed.');
    } else if (action === 'uninstall') {
        let stat;
        try { stat=fs.lstatSync(hookPath); } catch (e) { if(e.code!=='ENOENT')throw e; }
        if (!stat) {
            console.log('No hook installed.');
            return;
        }

        if (
            !stat.isFile() || stat.isSymbolicLink() ||
            ![HOOK, HOOK.replace('preflight check','preflight scan --fail-on-high')].includes(fs.readFileSync(hookPath, 'utf8'))
        ) {
            throw new Error(
                'Not a Preflight-managed hook.'
            );
        }

        fs.unlinkSync(hookPath);
        console.log('Preflight hook removed.');
    } else {
        throw new Error(
            'Use hook install or hook uninstall'
        );
    }
}