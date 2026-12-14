import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'
import { createIcons, AudioLines, Box, Download, Eye, EyeOff, Layers3, ListTree, Minus, Plus, Rotate3d, Scan, X } from 'lucide'
import { csvParse } from 'd3-dsv'
import parts from './parts.csv?raw'
import { assembly } from './models.js'

const find = selector => document.querySelector(selector)
const all = selector => document.querySelectorAll(selector)
const icons = { AudioLines, Box, Download, Eye, EyeOff, Layers3, ListTree, Minus, Plus, Rotate3d, Scan, X }
const refreshIcons = () => createIcons({ icons })
const viewport = find('#viewport')
const scene = new THREE.Scene()
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
renderer.shadowMap.enabled = true
renderer.shadowMap.type = THREE.PCFSoftShadowMap
renderer.domElement.setAttribute('aria-label', 'Three-dimensional hardware model')
viewport.append(renderer.domElement)
const room = new RoomEnvironment()
const environment = new THREE.PMREMGenerator(renderer)
scene.environment = environment.fromScene(room, .04).texture
scene.environmentIntensity = .85
environment.dispose()
room.dispose()
const light = new THREE.DirectionalLight(0xfff8ef, 2.1)
light.position.set(-85, 240, 90)
light.castShadow = true
Object.assign(light.shadow.camera, { left: -145, right: 145, top: 155, bottom: -130, near: 1, far: 500 })
light.shadow.mapSize.set(2048, 2048)
light.shadow.normalBias = .14
light.shadow.bias = -.0002
const floor = new THREE.Mesh(new THREE.PlaneGeometry(550, 550), new THREE.ShadowMaterial({ opacity: .105 }))
floor.rotation.x = -Math.PI / 2
floor.receiveShadow = true
scene.add(light, floor)

const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 1500)
const orbit = new OrbitControls(camera, renderer.domElement)
orbit.enablePan = false
orbit.minZoom = .48
orbit.maxZoom = 5
orbit.autoRotateSpeed = 1.3
const views = {
  board: { title: 'Gateway motherboard', scale: '01   /   Macro prototype', angle: [.55, .95, 1.15], spread: 0 },
  cartridge: { title: 'Glass cartridge', scale: '02   /   Macro prototype', angle: [.5, .68, 1.1], spread: 76 },
  mems: { title: 'Cryogenic MEMS', scale: '03   /   Proposed package', angle: [.48, .55, 1.2], spread: 88 }
}
let view = 'board', ports = 3, alternating = true, model, selected, bounds
let pendingFrame, animation
function render() {
  cancelAnimationFrame(pendingFrame)
  pendingFrame = requestAnimationFrame(() => renderer.render(scene, camera))
}
orbit.addEventListener('change', render)

function fit() {
  const aspect = viewport.clientWidth / viewport.clientHeight
  const envelope = new THREE.Box3()
  model.children.forEach((group, index) => {
    envelope.union(bounds[index].clone().translate(group.position))
  })
  const size = envelope.getSize(new THREE.Vector3())
  const offset = new THREE.Vector3(...views[view].angle).normalize()
  const horizontal = Math.hypot(offset.x, offset.z)
  const width = Math.hypot(size.x, size.z)
  const height = horizontal * size.y + offset.y * (offset.x * size.x + offset.z * size.z) / horizontal
  const half = Math.max(width / aspect, height) * .53
  Object.assign(camera, { left: -half * aspect, right: half * aspect, top: half, bottom: -half })
  camera.updateProjectionMatrix()
  const center = envelope.getCenter(new THREE.Vector3())
  camera.position.sub(orbit.target).add(center)
  orbit.target.copy(center)
  orbit.update()
  render()
}
function reset() {
  camera.zoom = 1
  camera.position.set(...views[view].angle).normalize().multiplyScalar(500).add(orbit.target)
  fit()
}
new ResizeObserver(() => {
  renderer.setSize(viewport.clientWidth, viewport.clientHeight, false)
  fit()
}).observe(viewport)

function separate(percent) {
  views[view].spread = percent
  find('#spread').value = percent
  find('output').textContent = `${percent}%`
  for (const group of model.children) group.position.y = group.userData.lift * percent / 100
  fit()
}
find('#spread').oninput = event => {
  cancelAnimationFrame(animation)
  separate(Number(event.target.value))
}
find('#explode').onclick = () => {
  cancelAnimationFrame(animation)
  const from = views[view].spread, to = from >= 50 ? 0 : 100
  const start = performance.now()
  function advance(time) {
    const progress = THREE.MathUtils.clamp((time - start) / 580, 0, 1)
    separate(Math.round(THREE.MathUtils.lerp(from, to, THREE.MathUtils.smoothstep(progress, 0, 1))))
    if (progress < 1) animation = requestAnimationFrame(advance)
  }
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) separate(to)
  else animation = requestAnimationFrame(advance)
}
find('#reset').onclick = reset
for (const [button, factor] of [['#plus', 1.2], ['#minus', 1 / 1.2]]) {
  find(button).onclick = () => {
    camera.zoom = THREE.MathUtils.clamp(camera.zoom * factor, orbit.minZoom, orbit.maxZoom)
    camera.updateProjectionMatrix()
    render()
  }
}
find('#spin').onclick = () => {
  orbit.autoRotate = !orbit.autoRotate
  find('#spin').setAttribute('aria-pressed', orbit.autoRotate)
  renderer.setAnimationLoop(orbit.autoRotate ? () => orbit.update() : null)
}

function select(group, highlight = true) {
  selected = group
  model.children.forEach((part, index) => {
    const active = group === part
    const row = find('#layers').children[index]
    row.classList.toggle('selected', active)
    row.firstElementChild.setAttribute('aria-current', active)
    part.traverse(child => child.material?.emissive?.set(active && highlight ? 0x503216 : 0))
  })
  find('#details strong').textContent = group.name
  find('#details p').textContent = group.userData.info
  render()
}
function layerList() {
  find('#layers').replaceChildren()
  for (const group of model.children) {
    const row = document.createElement('div')
    row.className = 'row'
    const label = document.createElement('button')
    const swatch = document.createElement('i')
    swatch.style.setProperty('--swatch', '#' + new THREE.Color(group.userData.accent).getHexString())
    label.append(swatch, group.name)
    const eye = document.createElement('button')
    function toggle(visible) {
      group.visible = visible
      row.classList.toggle('off', !visible)
      eye.title = `${visible ? 'Hide' : 'Show'} ${group.name}`
      eye.setAttribute('aria-label', eye.title)
      eye.innerHTML = `<i data-lucide="${visible ? 'eye' : 'eye-off'}"></i>`
      render()
    }
    toggle(true)
    eye.onclick = () => { toggle(!group.visible); refreshIcons() }
    label.onclick = () => {
      if (!group.visible) { toggle(true); refreshIcons() }
      select(group)
    }
    row.append(label, eye)
    find('#layers').append(row)
  }
  refreshIcons()
}

function load(next) {
  cancelAnimationFrame(animation)
  const previous = next === view ? selected?.name : null
  if (model) {
    scene.remove(model)
    model.traverse(child => {
      child.geometry?.dispose()
      child.material?.map?.dispose()
      child.material?.dispose()
    })
  }
  view = next
  model = assembly(view, ports, alternating)
  scene.add(model)
  bounds = model.children.map(group => new THREE.Box3().setFromObject(group))
  floor.position.y = Math.min(...bounds.map(box => box.min.y)) - .25
  find('h1').textContent = views[view].title
  find('#scale').textContent = views[view].scale
  find('#count').textContent = `${model.children.length} groups`
  find('#settings').hidden = view === 'mems'
  for (const [key, state] of [['view', view], ['count', String(ports)], ['pattern', alternating ? 'alternating' : 'aligned']]) {
    for (const button of all(`[data-${key}]`)) button.setAttribute('aria-pressed', button.dataset[key] === state)
  }
  layerList()
  select(model.children.find(group => group.name === previous) ?? model.children[view === 'mems' ? 2 : 0], false)
  separate(views[view].spread)
  reset()
}
for (const button of all('[data-view]')) button.onclick = () => load(button.dataset.view)
for (const button of all('[data-count]')) button.onclick = () => { ports = Number(button.dataset.count); load(view) }
for (const button of all('[data-pattern]')) button.onclick = () => { alternating = button.dataset.pattern === 'alternating'; load(view) }

let startPoint
const raycaster = new THREE.Raycaster()
viewport.onpointerdown = event => { startPoint = new THREE.Vector2(event.clientX, event.clientY) }
viewport.onclick = event => {
  const point = new THREE.Vector2(event.clientX, event.clientY)
  if (!startPoint || startPoint.distanceTo(point) > 5) return
  const rect = viewport.getBoundingClientRect()
  raycaster.setFromCamera({ x: (point.x - rect.left) / rect.width * 2 - 1, y: 1 - (point.y - rect.top) / rect.height * 2 }, camera)
  const hit = raycaster.intersectObjects(model.children.filter(part => part.visible))[0]
  if (!hit) return
  let group = hit.object
  while (group.parent !== model) group = group.parent
  select(group)
}

function download(blob, filename) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 30000)
}
find('#export').onclick = async event => {
  const button = event.currentTarget
  if (!model.children.some(group => group.visible)) return alert('Show at least one group before export.')
  button.disabled = true
  const name = view === 'mems' ? 'mems' : `${view}-${ports}-${alternating ? 'alternating' : 'aligned'}`
  const copy = model.clone()
  copy.scale.setScalar(.001)
  copy.userData.description = 'Illustrative assembly only; not dimensioned CAD.'
  copy.traverse(child => {
    if (!child.material) return
    child.material = child.material.clone()
    child.material.emissive?.set(0)
  })
  try {
    const bytes = await new GLTFExporter().parseAsync(copy, { binary: true, onlyVisible: true })
    download(new Blob([bytes], { type: 'model/gltf-binary' }), `cwm-${name}.glb`)
  } catch (error) {
    alert(`Export failed: ${error.message}`)
  } finally {
    button.disabled = false
  }
}
const table = csvParse(parts)
function addRow(section, values, tag) {
  const row = document.createElement('tr')
  for (const value of values) {
    const cell = document.createElement(tag)
    cell.textContent = value
    row.append(cell)
  }
  find(section).append(row)
}
addRow('thead', table.columns, 'th')
for (const entry of table) addRow('tbody', table.columns.map(key => entry[key]), 'td')
find('#parts').onclick = () => find('dialog').showModal()
find('#close').onclick = () => find('dialog').close()
find('#csv').onclick = () => download(new Blob([parts], { type: 'text/csv' }), 'cwm-macro-parts.csv')
load('board')