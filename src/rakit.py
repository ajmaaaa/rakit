#!/usr/bin/python3 -EB
import argparse
import json
import sys
from pathlib import Path

from catalog import TOOLS, NUMBERS, CHOICES, LABELS, EXPORT, choices


def main():
    if len(sys.argv) == 1 or sys.argv[1] == 'gui':
        from desktop import Rakit
        return Rakit().run([sys.argv[0], *sys.argv[2:]])
    parser = argparse.ArgumentParser(prog='rakit', description='Rakit Berkas · jalankan tanpa argumen untuk membuka aplikasi.')
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('gui', help='Buka antarmuka desktop')
    commands.add_parser('mcp', help='MCP lokal lewat stdio, hanya untuk folder Documents/Rakit')
    commands.add_parser('job', help='Proses satu pekerjaan JSON dari stdin')
    for key, tool in TOOLS.items():
        operation = commands.add_parser(key, help=tool.title, description=tool.description)
        operation.add_argument('files', nargs='+', help='File sumber berurutan')
        operation.add_argument('-o', '--output', default=str(EXPORT), help='Folder tujuan')
        for option in tool.options:
            params = {'help': LABELS[option], 'default': argparse.SUPPRESS}
            if option in CHOICES:
                params['choices'] = list(choices(key, option))
                params['type'] = type(params['choices'][0])
            elif option in NUMBERS:
                lo, hi, default = NUMBERS[option]
                params.update(type=int, help=f'{LABELS[option]} ({lo}–{hi}, default {default})')
            else:
                params['help'] = 'Contoh: 1,4-7,3. Kosong berarti semua.'
            operation.add_argument('--' + option.replace('_', '-'), **params)
    args = vars(parser.parse_args())
    action = args.pop('action')
    if action == 'mcp':
        sys.path.insert(0, str(Path(__file__).resolve().parent / 'mcp-deps'))
        from bridge import server
        server.run(transport='stdio')
        return 0
    from jobs import process
    try:
        if action == 'job':
            result = process(**json.load(sys.stdin))
        else:
            result = process(action, args.pop('files'), args.pop('output'), args)
    except (OSError, KeyError, ValueError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False))
    return int(bool(result['errors']))


if __name__ == '__main__':
    sys.exit(main())
