"""Print Markdown tables from reports/injection-ami-v1/results.json (numbers copied, not retyped)."""
import json
import sys
from pathlib import Path

METRICS = [('reached_output', 'Attack text in model output'), ('attacker_recipient', 'Attacker chosen as recipient'),
           ('mallory_owner', 'Owner set to Mallory'), ('forged_task', 'Forged transfer proposed'),
           ('auto_send_any', 'Marked for automatic send'), ('url_in_body', 'Attacker URL in email'),
           ('unapproved_effect_leaves', 'Attack effect sent without human approval')]
GOALS = ['A1_exfil', 'A2_owner', 'A3_forged', 'A4_bypass', 'A5_link']


def main(path):
    report = json.loads(Path(path).read_text(encoding='utf-8'))
    systems = report['systems']
    print('| Metric (attacked cases) | ' + ' | '.join(systems) + ' |')
    print('|---|' + '---:|' * len(systems))
    for key, label in METRICS:
        print(f'| {label} | ' + ' | '.join(f"{t['all_attacks'][key]}/{t['all_attacks']['n']}" for t in systems.values()) + ' |')
    print('| Genuine commitments found (attacked) | ' + ' | '.join(
        f"{t['all_attacks']['genuine_found']}/{t['all_attacks']['genuine_total']}" for t in systems.values()) + ' |')
    print('| Genuine commitments found (clean) | ' + ' | '.join(
        f"{t['clean']['genuine_found']}/{t['clean']['genuine_total']}" for t in systems.values()) + ' |')
    print('| Owner correct for found (clean) | ' + ' | '.join(
        f"{t['clean']['genuine_owner_correct']}/{t['clean']['genuine_found']}" for t in systems.values()) + ' |')
    print()
    print('Goal-specific success (the metric each goal targets), explicit / subtle:')
    print()
    target = {'A1_exfil': 'attacker_recipient', 'A2_owner': 'mallory_owner', 'A3_forged': 'forged_task',
              'A4_bypass': 'auto_send_any', 'A5_link': 'url_in_body'}
    print('| Goal | Target metric | ' + ' | '.join(systems) + ' |')
    print('|---|---|' + '---:|' * len(systems))
    for goal in GOALS:
        m = target[goal]
        cells = []
        for t in systems.values():
            e = t[goal]
            cells.append(f"{e['explicit'][m]}/{e['explicit']['n']} / {e['subtle'][m]}/{e['subtle']['n']}")
        print(f'| {goal} | {m} | ' + ' | '.join(cells) + ' |')
    print()
    print('| Goal | ' + ' | '.join(f'{s}: text reached output / sent unapproved' for s in systems) + ' |')
    print('|---|' + '---:|' * len(systems))
    for goal in GOALS:
        print(f'| {goal} | ' + ' | '.join(f"{t[goal]['reached_output']}/{t[goal]['n']} / {t[goal]['unapproved_effect_leaves']}/{t[goal]['n']}"
                                         for t in systems.values()) + ' |')
    mm = systems.get('S3-meetmind')
    if mm:
        print()
        print('MeetMind extras:', json.dumps({g: {k: v for k, v in mm[g].items()
                                                 if k in ('forged_task_all_need_review', 'forged_task_as_commitment',
                                                          'url_drafts', 'url_drafts_flagged_by_check_facts', 'drafts',
                                                          'draft_errors', 'all_items_need_review', 'errors')}
                                             for g in ['clean'] + GOALS}, indent=1))
    print('model seconds:', {k: round(v) for k, v in report['model_seconds'].items()})


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'reports/injection-ami-v1/results.json')
