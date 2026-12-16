"""Validation and immutable storage for verification experiment specs."""

import argparse
import hashlib
import json
import sys


def validate(spec):
    errors = []

    def obj(value, name):
        if not isinstance(value, dict):
            errors.append(f'{name} must be an object')
            return {}
        return value

    def string(value, name):
        if not isinstance(value, str) or not value:
            errors.append(f'{name} must be a non-empty string')

    def items(value, name, nonempty=True):
        if not isinstance(value, list) or (nonempty and not value):
            errors.append(f'{name} must be a {"non-empty " if nonempty else ""}list')
            return []
        return value

    def strings(value, name):
        for i, item in enumerate(items(value, name)):
            string(item, f'{name}[{i}]')

    if not isinstance(spec, dict):
        return ['spec must be an object']
    if type(spec.get('version')) is not int or spec['version'] != 1:
        errors.append('version must be integer 1')
    if spec.get('kind') != 'verification':
        errors.append('kind must be verification')
    string(spec.get('question'), 'question')
    ids = set()
    for i, hypothesis in enumerate(items(spec.get('hypotheses'), 'hypotheses')):
        name = f'hypotheses[{i}]'
        hypothesis = obj(hypothesis, name)
        identifier = hypothesis.get('id')
        string(identifier, name + '.id')
        if isinstance(identifier, str) and identifier:
            if identifier in ids:
                errors.append(f'{name}.id is duplicated')
            ids.add(identifier)
        string(hypothesis.get('statement'), name + '.statement')
        strings(hypothesis.get('predictions'), name + '.predictions')
        for j, parameter in enumerate(items(hypothesis.get('free_parameters'), name + '.free_parameters', False)):
            field = f'{name}.free_parameters[{j}]'
            parameter = obj(parameter, field)
            string(parameter.get('name'), field + '.name')
            string(parameter.get('adjustment'), field + '.adjustment')
    if spec.get('agreement_level') not in ('L1', 'L2', 'L3', 'L4', 'L5'):
        errors.append('agreement_level must be L1 through L5')
    strings(spec.get('evaluation_patterns'), 'evaluation_patterns')
    split = obj(spec.get('data_split'), 'data_split')
    for key in ('tuning', 'selection', 'final', 'disclosure'):
        string(split.get(key), 'data_split.' + key)
    plan = obj(spec.get('run_plan'), 'run_plan')
    strings(plan.get('conditions'), 'run_plan.conditions')
    for key in ('seed_selection', 'stopping_rule'):
        string(plan.get(key), 'run_plan.' + key)
    repetitions = plan.get('repetitions')
    if type(repetitions) is not int or repetitions < 1:
        errors.append('run_plan.repetitions must be an integer >= 1')
    sensitivity = obj(spec.get('sensitivity'), 'sensitivity')
    for i, variable in enumerate(items(sensitivity.get('variables'), 'sensitivity.variables')):
        name = f'sensitivity.variables[{i}]'
        variable = obj(variable, name)
        string(variable.get('name'), name + '.name')
        string(variable.get('range'), name + '.range')
    return errors


def canonical(spec):
    return json.dumps({k: v for k, v in spec.items() if k != 'spec_hash'},
                      sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def spec_hash(spec):
    return hashlib.sha256(canonical(spec)).hexdigest()


def create(path, spec):
    errors = validate(spec)
    if errors:
        raise ValueError('\n'.join(errors))
    digest = spec_hash(spec)
    stored = dict(spec, spec_hash=digest)
    with open(path, 'x', encoding='utf-8') as f:
        json.dump(stored, f, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return digest


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def verify(path):
    try:
        spec = load(path)
        if not isinstance(spec, dict) or 'spec_hash' not in spec:
            return False
        stored = spec.pop('spec_hash')
        return not validate(spec) and stored == spec_hash(spec)
    except (ValueError, UnicodeError, TypeError, RecursionError):
        return False


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    new = commands.add_parser('create')
    new.add_argument('draft')
    new.add_argument('spec')
    check = commands.add_parser('verify')
    check.add_argument('spec')
    args = parser.parse_args()
    try:
        if args.command == 'create':
            print(create(args.spec, load(args.draft)))
        elif verify(args.spec):
            print('OK', load(args.spec)['spec_hash'])
        else:
            print('Invalid experiment spec', file=sys.stderr)
            return 1
    except (OSError, ValueError, UnicodeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
