#!/usr/bin/env python3
"""Manual mining control through HA REST; Python stdlib only, no write retries."""
import argparse
import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # Do not forward the HA access token to another URL.


def post(base_url, path, entity_id, token, timeout):
    request = Request(base_url + '/api/services/' + path,
                      data=json.dumps({'entity_id': entity_id}).encode(), method='POST',
                      headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
    try:
        with build_opener(NoRedirect).open(request, timeout=timeout) as response:
            data = json.loads(response.read(1_000_000))
            if not isinstance(data, (list, dict)):
                raise ValueError('Unexpected response')
    except HTTPError as error:
        code = error.code
        error.close()
        raise RuntimeError(f'HA returned HTTP {code}; no retry. Check the URL, access, and actual miner state.') from None
    except (URLError, OSError, ValueError):
        raise RuntimeError('No valid HA acknowledgement; outcome may be unknown. Check actual miner state before retrying.') from None


def control(action, base_url, helper=None, button=None, *, token=None, timeout=90, schedule_switch=None):
    """Manual start/stop holds tariff control; auto re-enables its current schedule."""
    url = urlsplit(base_url)
    if (url.scheme not in ('http', 'https') or not url.netloc or url.username or url.password
            or url.query or url.fragment):
        raise ValueError('Use the HA base URL without credentials, query, or fragment')
    if action not in ('stop', 'start', 'auto'):
        raise ValueError('Action must be stop, start, or auto')
    if bool(helper) == bool(schedule_switch):
        raise ValueError('Provide exactly one schedule switch or legacy tariff helper')
    if schedule_switch:
        if not re.fullmatch(r'switch\.[a-z0-9_]+', schedule_switch):
            raise ValueError('Provide the Automatic schedule switch entity ID')
        domain, control_entity = 'switch', schedule_switch
    else:
        if not re.fullmatch(r'input_boolean\.[a-z0-9_]+', helper):
            raise ValueError('Provide the tariff control input_boolean entity ID')
        domain, control_entity = 'input_boolean', helper
    if action != 'auto' and not re.fullmatch(r'button\.[a-z0-9_]+', button or ''):
        raise ValueError('Provide the matching Suspend/Resume mining button entity ID')
    if not token or any(char.isspace() for char in token):
        raise ValueError('Set HA_WHATSMINER_TOKEN to a HA access token')
    if not 1 <= timeout <= 300:
        raise ValueError('Timeout must be between 1 and 300 seconds')
    base_url = base_url.rstrip('/')
    post(base_url, domain + ('/turn_on' if action == 'auto' else '/turn_off'),
         control_entity, token, timeout)
    if action != 'auto':
        post(base_url, 'button/press', button, token, timeout)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['stop', 'start', 'auto'])
    parser.add_argument('--ha-url', required=True, help='Reachable HA URL, for example http://10.3.0.2')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--schedule-switch', help='HA-WhatsMiner Automatic schedule switch entity ID')
    group.add_argument('--helper', help='Legacy tariff control input_boolean entity ID')
    parser.add_argument('--button', help='Suspend mining for stop, Resume mining for start; not used for auto')
    parser.add_argument('--timeout', type=int, default=90)
    args = parser.parse_args(argv)
    try:
        control(args.action, args.ha_url, args.helper, args.button,
                token=os.environ.get('HA_WHATSMINER_TOKEN'), timeout=args.timeout,
                schedule_switch=args.schedule_switch)
    except (ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print('HA request accepted. Verify actual power/hash rate; this is not physical-state confirmation.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
