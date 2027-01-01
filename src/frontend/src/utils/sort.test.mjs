import test from 'node:test'
import assert from 'node:assert/strict'
import { sortLocal, sortTv, isSameList, nextCount } from './sort.js'

const names = (list) => list.map(i => i.name || i.content_id).join(' ')

test('local images by time or name', () => {
  const images = [{ name: 'b10', mtime: 2 }, { name: 'B9', mtime: 3.5 }, { name: 'a', mtime: 1 }]
  assert.equal(names(sortLocal(images, 'newest')), 'B9 b10 a')
  assert.equal(names(sortLocal(images, 'oldest')), 'a b10 B9')
  assert.equal(names(sortLocal(images, 'name')), 'a B9 b10')
  assert.equal(names(images), 'b10 B9 a') // the list itself does not change
})

test('the same time: by name in both directions', () => {
  const images = [{ name: 'b', mtime: 1 }, { name: 'a', mtime: 1 }, { name: 'c' }]
  assert.equal(names(sortLocal(images, 'newest')), 'a b c')
  assert.equal(names(sortLocal(images, 'oldest')), 'c a b')
})

test('TV artwork by date, and without a date at the end', () => {
  const art = [
    { content_id: 'SAM-1' },
    { content_id: 'MY_F0003', image_date: '2026:01:02 10:00:00' },
    { content_id: 'MY_F0001', image_date: '2026:11:02 10:00:00' },
    { content_id: 'MY_F0002', image_date: '2026:01:02 09:00:00' }
  ]
  assert.equal(names(sortTv(art, 'newest')), 'MY_F0001 MY_F0003 MY_F0002 SAM-1')
  assert.equal(names(sortTv(art, 'oldest')), 'MY_F0002 MY_F0003 MY_F0001 SAM-1')
})

test('TV artwork without dates: by content id', () => {
  const art = ['MY_F99', 'MY_F100', 'MY_F98'].map(content_id => ({ content_id }))
  assert.equal(names(sortTv(art, 'newest')), 'MY_F100 MY_F99 MY_F98')
  assert.equal(names(sortTv(art, 'oldest')), 'MY_F98 MY_F99 MY_F100')
})

test('the same list with some images more or less', () => {
  const [a, b, c, d] = ['a', 'b', 'c', 'd'].map(name => ({ name }))
  assert.equal(isSameList([a, c], [a, b, c]), true) // "Hide on TV" after an upload
  assert.equal(isSameList([a, d, b, c], [a, b, c]), true) // a picture left the TV
  assert.equal(isSameList([d, a, c], [a, b, c]), true) // one new, and one deleted
  assert.equal(isSameList([a, b], [a, b]), true)
  assert.equal(isSameList([c, b, a], [a, b, c]), false) // another order
  assert.equal(isSameList([{ ...a }, { ...b }], [a, b]), false) // another folder, or "Try again"
  assert.equal(isSameList([], [a]), false)
  assert.equal(isSameList([a], []), false)
})

test('the number of images to show after the list changed', () => {
  const list = Array.from({ length: 96 }, (_, i) => ({ name: `${i}` }))
  const old = list.slice(0, 48)
  assert.equal(nextCount(48, list, old, 24), 72) // the next page of the museum, at the end of the list
  assert.equal(nextCount(24, list, old, 24), 24) // the user is not at the end
  assert.equal(nextCount(72, old.slice(1), old, 24), 72)
  assert.equal(nextCount(72, list.slice(50), old, 24), 24) // another list
  assert.equal(nextCount(72, [], old, 24), 24)
})
