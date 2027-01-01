// Keeps the browser history in step with what is open on the page.
//
// Each open dialog, each selection and each place that the user came from has one
// history entry. Thus the Back button of the phone undoes one of them, and not the page.
//
// history.go() is asynchronous. So this code compares the depth of the current entry with
// the depth that the page needs, and does one traversal at a time. A dialog that closes
// while another one opens needs no history call at all.
//
// history.state: { back: { places: ['local', 'museums'], depth: 2 } }

const withTab = (url, tab) => {
  const [path, search = ''] = url.split('?')
  const params = new URLSearchParams(search)
  params.set('tab', tab)
  return `${path}?${params}`
}

export function createBack({
  history,
  url, // path and search of the page at the start
  place,
  currentPlace = (id) => id, // the name of a place in an old history entry can have changed
  onPlace = () => {},
  onLayers = () => {},
  schedule = queueMicrotask
}) {
  const saved = Array.isArray(history.state?.back?.places) ? history.state.back : null
  // After a reload the places are still in the history, but the dialogs are closed
  let places = saved ? [...saved.places.slice(0, -1).map(currentPlace), place] : [place]
  let layers = []
  let depth = saved ? saved.depth : 0 // of the current history entry
  let target = null // depth at the end of the traversal that is in progress
  let scheduled = false

  const wanted = () => places.length - 1 + layers.length

  const write = (method) =>
    history[method]({ ...history.state, back: { places: [...places], depth } }, '', url)

  const settle = () => {
    scheduled = false
    if (target !== null) return
    if (depth > wanted()) {
      target = wanted()
      history.go(target - depth)
      return
    }
    if (depth === wanted()) write('replaceState')
    while (depth < wanted()) {
      depth++
      write('pushState')
    }
  }

  const change = () => {
    if (scheduled) return
    scheduled = true
    schedule(settle)
  }

  const setPlaces = (next) => {
    places = next
    url = withTab(url, places.at(-1))
    onPlace(places.at(-1))
  }

  const setLayers = (next) => {
    layers = next
    onLayers(layers)
  }

  const closeLayer = (layer) => {
    setLayers(layers.filter(l => l !== layer))
    layer.close()
  }

  // One press of the Back button
  const undo = () => {
    const layer = layers.findLast(l => !l.selection) ||
      layers.findLast(l => l.selection && l.isVisible())
    if (layer) closeLayer(layer)
    else if (places.length > 1) setPlaces(places.slice(0, -1))
    else if (layers.length > 0) closeLayer(layers.at(-1))
  }

  // For the `popstate` event
  const onPopState = (state) => {
    const before = target ?? depth
    depth = state?.back?.depth ?? 0
    if (target !== null) {
      if (depth > target) return
      target = null
    }
    for (let i = depth; i < before; i++) undo()
    settle()
  }

  settle()

  return {
    onPopState,
    // Returns a function that removes the layer, for a layer that the page closes itself
    open({ close, selection = false, isVisible = () => true }) {
      const layer = { close, selection, isVisible }
      setLayers([...layers, layer])
      change()
      return () => {
        if (!layers.includes(layer)) return
        setLayers(layers.filter(l => l !== layer))
        change()
      }
    },
    goTo(next, { replace = false } = {}) {
      if (next === places.at(-1)) return
      setPlaces([...(replace ? places.slice(0, -1) : places), next])
      change()
    },
    // Changes URL parameters. An empty value removes the parameter.
    setParams(values) {
      const [path, search = ''] = url.split('?')
      const params = new URLSearchParams(search)
      for (const [key, value] of Object.entries(values)) {
        if (value) params.set(key, value)
        else params.delete(key)
      }
      url = withTab(`${path}?${params}`, places.at(-1))
      change()
    }
  }
}
