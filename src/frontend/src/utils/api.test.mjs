// Run: npm test (in src/frontend)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { requestJson, uploadOutcome, photosOutcome, itemCount } from './api.js';

const reply = (status, body) => async () => new Response(typeof body === 'string' ? body : JSON.stringify(body), { status });

test('requestJson: returns the body of a good reply', async () => {
  assert.deepEqual(await requestJson('/x', undefined, reply(200, { a: 1 })), { a: 1 });
});

test('requestJson: an HTTP error throws the detail of the backend', async () => {
  await assert.rejects(requestJson('/x', undefined, reply(503, { detail: 'No TV configured' })), { message: 'No TV configured', status: 503 });
});

test('requestJson: an HTTP error without a usable detail still gives text', async () => {
  await assert.rejects(requestJson('/x', undefined, reply(500, '<html>')), { message: 'Request failed (500)' });
  await assert.rejects(requestJson('/x', undefined, reply(422, { detail: [{ msg: 'bad' }] })), { message: 'Request failed (422)' });
});

test('uploadOutcome: all good', () => {
  const o = uploadOutcome([{ path: 'a.jpg', success: true }, { object_id: 7, success: true }]);
  assert.deepEqual(o, { failed: [], message: 'Uploaded 2 images to the TV', type: 'success' });
});

test('uploadOutcome: one good image uses the singular', () => {
  assert.equal(uploadOutcome([{ path: 'a.jpg', success: true }]).message, 'Uploaded 1 image to the TV');
});

test('uploadOutcome: a partial failure is an error, with the count and the first reason', () => {
  const bad = { path: 'b.jpg', success: false, error: 'TV timeout' };
  const o = uploadOutcome([{ path: 'a.jpg', success: true }, bad]);
  assert.deepEqual(o.failed, [bad]);
  assert.equal(o.type, 'error');
  assert.equal(o.message, '1 of 2 images failed to upload: TV timeout');
});

test('uploadOutcome: no results is an error, not a success', () => {
  assert.equal(uploadOutcome([]).type, 'error');
  assert.equal(uploadOutcome(undefined).type, 'error');
});

test('itemCount: singular and plural', () => {
  assert.deepEqual([0, 1, 2].map((n) => itemCount(n, 'item')), ['0 items', '1 item', '2 items']);
});

test('photosOutcome: names the photo that failed', () => {
  const images = [{ name: 'a.jpg' }];
  const failed = [{ name: 'b.gif', error: 'Not a photo' }];
  assert.deepEqual(photosOutcome({ images, failed: [] }), { message: 'Added 1 photo to the folder "From phone"', type: 'success' });
  assert.deepEqual(photosOutcome({ images, failed }), { message: '1 of 2 photos not added: b.gif: Not a photo', type: 'error' });
  assert.equal(photosOutcome({ images: [], failed: [] }).type, 'error');
});
