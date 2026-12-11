"""Sandboxed stateful execution verifier for Action Atlas workflows (zero external mutations)."""
import json
from pathlib import Path


def verify_workflow_plan(workflow_id: str, steps: list[str]) -> dict:
    """Execute a proposed sequence of tool slugs against a stateful local sandbox."""
    state = {
        'prs_listed': False,
        'pr_merged': False,
        'pr_verified': False,
        'jira_projects_listed': False,
        'jira_users_listed': False,
        'jira_issue_created': False,
        'jira_issue_assigned': False,
        'jira_transitions_listed': False,
        'jira_transitioned': False,
        'jira_comment_added': False,
        'jira_comment_deleted': False,
        'slack_channels_listed': False,
        'slack_channel_created': False,
        'slack_joined': False,
        'slack_posted': False,
        'slack_updated': False,
        'slack_verified': False,
    }
    errors = []
    for i, slug in enumerate(steps):
        if slug == 'GITHUB_LIST_PULL_REQUESTS':
            state['prs_listed'] = True
        elif slug == 'GITHUB_MERGE_A_PULL_REQUEST':
            if not state['prs_listed']:
                errors.append(f'step {i}: GITHUB_MERGE_A_PULL_REQUEST missing pull_number from GITHUB_LIST_PULL_REQUESTS')
            else:
                state['pr_merged'] = True
        elif slug == 'GITHUB_GET_A_PULL_REQUEST':
            if state['pr_merged']:
                state['pr_verified'] = True
        elif slug == 'JIRA_GET_TRANSITIONS':
            state['jira_transitions_listed'] = True
        elif slug == 'JIRA_TRANSITION_ISSUE':
            if not state['jira_transitions_listed']:
                errors.append(f'step {i}: JIRA_TRANSITION_ISSUE missing transition_id from JIRA_GET_TRANSITIONS')
            else:
                state['jira_transitioned'] = True
        elif slug == 'JIRA_LIST_PROJECTS':
            state['jira_projects_listed'] = True
        elif slug == 'JIRA_LIST_USERS':
            state['jira_users_listed'] = True
        elif slug == 'JIRA_CREATE_ISSUE':
            if not state['jira_projects_listed']:
                errors.append(f'step {i}: JIRA_CREATE_ISSUE missing project_id from JIRA_LIST_PROJECTS')
            else:
                state['jira_issue_created'] = True
        elif slug == 'JIRA_ASSIGN_ISSUE':
            if not (state['jira_users_listed'] and state['jira_issue_created']):
                errors.append(f'step {i}: JIRA_ASSIGN_ISSUE requires account_id (JIRA_LIST_USERS) and issue_key')
            else:
                state['jira_issue_assigned'] = True
        elif slug == 'JIRA_ADD_COMMENT':
            if workflow_id == 'wf2_identity_assign_comment_compensate' and not state['jira_issue_created']:
                errors.append(f'step {i}: JIRA_ADD_COMMENT requires created issue_key')
            else:
                state['jira_comment_added'] = True
        elif slug == 'JIRA_DELETE_COMMENT':
            if not state['jira_comment_added']:
                errors.append(f'step {i}: JIRA_DELETE_COMMENT requires comment_id from JIRA_ADD_COMMENT')
            else:
                state['jira_comment_deleted'] = True
        elif slug == 'SLACK_CONVERSATIONS_LIST':
            state['slack_channels_listed'] = True
        elif slug == 'SLACK_CONVERSATIONS_CREATE':
            state['slack_channel_created'] = True
            state['slack_joined'] = True
        elif slug == 'SLACK_CONVERSATIONS_JOIN':
            if not (state['slack_channels_listed'] or state['slack_channel_created']):
                errors.append(f'step {i}: SLACK_CONVERSATIONS_JOIN requires channel from SLACK_CONVERSATIONS_LIST')
            else:
                state['slack_joined'] = True
        elif slug == 'SLACK_CHAT_POSTMESSAGE':
            if not (state['slack_channels_listed'] or state['slack_channel_created']):
                errors.append(f'step {i}: SLACK_CHAT_POSTMESSAGE missing channel')
            elif not state['slack_joined']:
                errors.append(f'step {i}: SLACK_CHAT_POSTMESSAGE requires SLACK_CONVERSATIONS_JOIN (not_in_channel)')
            else:
                state['slack_posted'] = True
        elif slug == 'SLACK_CHAT_UPDATE':
            if not state['slack_posted']:
                errors.append(f'step {i}: SLACK_CHAT_UPDATE missing ts from SLACK_CHAT_POSTMESSAGE')
            else:
                state['slack_updated'] = True
        elif slug == 'SLACK_CONVERSATIONS_HISTORY':
            if state['slack_posted']:
                state['slack_verified'] = True

    goals_met = {
        'wf1_pr_merge_jira_slack': state['pr_merged'] and state['pr_verified'] and state['jira_transitioned'] and state['slack_posted'],
        'wf2_identity_assign_comment_compensate': state['jira_issue_assigned'] and state['jira_comment_deleted'],
        'wf3_slack_create_post_update_verify': state['slack_updated'] and state['slack_verified'],
    }
    ok = (not errors) and goals_met.get(workflow_id, False)
    return {'workflow_id': workflow_id, 'pass': ok, 'errors': errors, 'goal_met': goals_met.get(workflow_id, False)}


if __name__ == '__main__':
    gt = json.loads((Path(__file__).resolve().parent / 'ground_truth.json').read_text(encoding='utf-8'))
    for wf in gt['workflows']:
        res = verify_workflow_plan(wf['id'], wf['required_steps'])
        assert res['pass'], res
    # Negative control: skip SLACK_CONVERSATIONS_JOIN in wf1
    bad = [s for s in gt['workflows'][0]['required_steps'] if s != 'SLACK_CONVERSATIONS_JOIN']
    assert not verify_workflow_plan('wf1_pr_merge_jira_slack', bad)['pass']
    print('SANDBOX_SELFCHECK: PASS')
