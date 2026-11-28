"""Read Lonza's regional Workday searches without inventing posting times."""
import json
from urllib.request import Request, urlopen

ROOT = 'https://lonza.wd3.myworkdayjobs.com'
API = ROOT + '/wday/cxs/lonza/Lonza_Careers'
QUERIES = ('Portsmouth', 'Boston', 'Morristown')


def read(url, body=None):
    data = None if body is None else json.dumps(body).encode()
    with urlopen(Request(url, data=data, headers={'Content-Type': 'application/json',
                                                 'Accept-Language': 'en-US'}), timeout=15) as response:
        return json.load(response)


def jobs():
    rows = {}
    for query in QUERIES:
        offset = 0
        total = None
        while True:
            page = read(API + '/jobs', {'limit': 20, 'offset': offset,
                                      'searchText': query, 'appliedFacets': {}})
            if total is None:
                total = page['total']
            batch = page['jobPostings']
            for post in batch:
                path = post['externalPath']
                if not path.startswith('/job/') or path in rows:
                    continue
                row = {'id': path, 'title': post['title'], 'first_published': None,
                       'absolute_url': ROOT + '/en-US/Lonza_Careers' + path,
                       'location': {'name': post.get('locationsText', '')}, 'content': ''}
                # Old postings still contribute to duplicate detection. Relative dates
                # never become exact times. Inspect today's postings for original dates.
                if post.get('postedOn') == 'Posted Today':
                    detail = read(API + path)['jobPostingInfo']
                    row.update(title=detail['title'], content=detail.get('jobDescription', ''),
                               first_published=detail.get('startDate'),
                               location={'name': detail.get('location', row['location']['name'])})
                rows[path] = row
            offset += len(batch)
            if offset >= total:
                break
            if not batch:
                raise ValueError('Incomplete Lonza search results')
    return list(rows.values())
