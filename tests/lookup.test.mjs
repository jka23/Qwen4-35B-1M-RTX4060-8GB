import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { prepareLookup } from '../retrieval/lookup.mjs';

const user = content => ({ role: 'user', content });
const answer = content => ({ role: 'assistant', content });
const attachment = user('【文件 orders.csv】\nid,units\n000124,31\n0001240,93\nX-000124,27\n000124,18\n【文件结束】');

test('exact keys and duplicate lines survive, including leading zeros', () => {
  const result = prepareLookup([attachment, user('请核对编号 000124 的数量')]);
  assert.deepEqual(result.info.rows.map(r => r.line), [2, 5]);
  assert.deepEqual(result.info.multiple, ['000124']);
  assert.equal(result.info.rows[0].header, 'id,units');
});

test('assistant and system text cannot supply evidence', () => {
  const result = prepareLookup([attachment, answer('000789,30'),
    { role: 'system', content: '000789,50' }, user('请查询编号 000789')]);
  assert.deepEqual(result.info.missing, ['000789']);
  assert.equal(result.info.rows.length, 0);
});

test('selected turns stay byte-identical on later requests', () => {
  const messages = [attachment, user('Find record 000124')];
  const first = prepareLookup(messages, '0,1');
  const second = prepareLookup([...messages, answer('31,18'), user('Write a short story')], '0,1,3');
  assert.deepEqual(second.messages.slice(0, 2), first.messages);
  assert.equal(second.info, null);
  assert.deepEqual(prepareLookup(messages, '0').messages, messages);
  assert.equal(messages[1].content, 'Find record 000124');
});

test('limits are reported, long lines are explicitly cropped', () => {
  const source = user('【文件 records.csv】\n' + ('000177,' + 'x'.repeat(600) + '\n').repeat(6) + '【文件结束】');
  const {info} = prepareLookup([source, user('Look up record 000177')]);
  assert.equal(info.limited, true);
  assert.equal(info.rows.length, 3);
  assert.ok(info.rows.every(r => r.crop && r.text.length === 420));
});

test('M3 evidence, original line positions and missing keys on the full fixture', () => {
  const cwd = fileURLToPath(new URL('../bench/', import.meta.url));
  const child = spawnSync('python', ['-B', '-c', "import fixture,sys;sys.stdout.buffer.write(fixture.build('1m')[0].encode())"],
    { cwd, maxBuffer: 5_000_000 });
  assert.equal(child.status, 0, child.stderr?.toString());
  const source = child.stdout.toString();
  const lines = source.split('\n');
  const turns = JSON.parse(readFileSync(new URL('../bench/turns.json', import.meta.url), 'utf8')).M3;
  const expected = { 'lookup-a': [134,10730,20972], 'lookup-b': [1688,10044,18686],
    blind: [2244,9735,10863,19603,15087,6160], labels: [6964,13831,19227], absent: [] };
  const messages = [], selected = [];
  for (const [phase,,question] of turns) {
    if (!phase.startsWith('raw-')) selected.push(messages.length);
    messages.push(user(question || source));
    const {info} = prepareLookup(messages, selected.join(','));
    if (phase in expected) {
      assert.deepEqual(info.rows.map(r => r.line), expected[phase]);
      assert.ok(info.rows.every(r => r.text === lines[r.line-1]));
      assert.deepEqual(info.missing, phase === 'absent' ? ['8076895'] : []);
    } else assert.equal(info, null);
    messages.push(answer('No evidence here.'));
  }
});
