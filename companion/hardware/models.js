import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'

const pcb = 0x12605b, solder = 0xabbac0, copper = 0xd47a44, gold = 0xe9b449
const black = 0x202c34, green = 0x249457, ivory = 0xf8f4dd, ink = 0xe2f7eb
const orange = 0xff6027, cyan = 0x34c9d5, steel = 0x526677
const quarterTurn = Math.PI / 2

function layer(root, name, accent, info, lift) {
  const group = new THREE.Group()
  group.name = name
  group.userData = { accent, info, lift }
  root.add(group)
  return group
}

function mesh(parent, geometry, color, pos, opacity = 1) {
  const metal = [solder, copper, gold, steel].includes(color)
  const material = new THREE.MeshStandardMaterial({ color, metalness: metal ? .76 : .08,
    roughness: metal ? .31 : .54, transparent: opacity < 1, opacity, depthWrite: opacity === 1 })
  const part = new THREE.Mesh(geometry, material)
  part.position.set(...pos)
  part.castShadow = opacity === 1
  part.receiveShadow = true
  parent.add(part)
  return part
}

function box(parent, color, pos, size, radius = 0, opacity = 1) {
  return mesh(parent, radius ? new RoundedBoxGeometry(...size, 2, radius) : new THREE.BoxGeometry(...size), color, pos, opacity)
}

function disc(parent, color, pos, radius, height) {
  return mesh(parent, new THREE.CylinderGeometry(radius, radius, height, 48), color, pos)
}

function wire(parent, color, points, radius = .32) {
  const curve = new THREE.CatmullRomCurve3(points.map(point => new THREE.Vector3(...point)))
  return mesh(parent, new THREE.TubeGeometry(curve, 24, radius, 7), color, [0, 0, 0])
}

function frame(parent, color, [cx, cy, cz], [width, height, depth], rim) {
  for (const sign of [-1, 1]) {
    box(parent, color, [cx, cy, cz + sign * (depth - rim) / 2], [width, height, rim], .35)
    box(parent, color, [cx + sign * (width - rim) / 2, cy, cz], [rim, height, depth - 2 * rim], .35)
  }
}

function print(parent, text, pos, width, color = '#eafff7', angle = 0) {
  const canvas = document.createElement('canvas')
  const context = canvas.getContext('2d')
  const font = 'bold 64px monospace'
  context.font = font
  canvas.width = Math.ceil(context.measureText(text).width + 8)
  canvas.height = 78
  context.font = font
  context.fillStyle = color
  context.fillText(text, 4, 59)
  const map = new THREE.CanvasTexture(canvas)
  map.colorSpace = THREE.SRGBColorSpace
  map.anisotropy = 4
  const label = new THREE.Mesh(new THREE.PlaneGeometry(width, width * 78 / canvas.width),
    new THREE.MeshBasicMaterial({ map, transparent: true, depthWrite: false }))
  label.position.set(...pos)
  label.rotation.set(-quarterTurn, 0, angle)
  parent.add(label)
}

function chip(parent, pos, size, pins, text) {
  const [cx, cy, cz] = pos, [width, height, depth] = size
  box(parent, black, pos, size, .35)
  for (const side of [-1, 1]) {
    for (let pin = 0; pin < pins; pin++) {
      box(parent, solder, [cx + side * (width / 2 + .5), cy - height * .26, cz + ((pin + .5) / pins - .5) * depth],
        [1.25, height * .48, depth / pins * .54])
    }
  }
  if (text) print(parent, text, [cx, cy + height / 2 + .02, cz], width * .84, '#c0ceca')
}

function plug(parent, pos, count) {
  const [cx, cy, cz] = pos
  box(parent, black, pos, [count * 2.4 + 3, 3, 6], .45)
  for (let pin = 0; pin < count; pin++) {
    box(parent, gold, [cx + (pin - (count - 1) / 2) * 2.4, cy + 1.55, cz], [1.15, .2, 3.4])
  }
  box(parent, orange, [cx, cy + .55, cz + 3.1], [4, 2, .65])
}

function glass(parent, pos, size) {
  const pane = box(parent, 0x9ae5e9, pos, size, .45, .36)
  pane.material.roughness = .16
  frame(parent, 0x6fbcc1, pos, size, .32)
}

function slide(parent, index, alternating, height) {
  const flipped = alternating && index % 2 === 1
  const center = flipped ? 23 : -23
  glass(parent, [0, height, 0], [76, 1.3, 25])
  disc(parent, gold, [center, height + .92, 0], 9.7, .55)
  disc(parent, ivory, [center, height + 1.38, 0], 7.45, .45)
  disc(parent, solder, [center, height + 1.66, 0], 6.92, .12)
  for (const side of [-1, 1]) {
    const start = center + (side === 1 ? 2 : -8.4)
    disc(parent, solder, [start, height + (side === 1 ? 1.85 : 1.37), 0], .82, .6)
    wire(parent, side === 1 ? orange : black, [[start, height + (side === 1 ? 2 : 1.5), 0],
      [start, height + 2.45, 5], [start * .89, height + 1.3, 10 + side * .5],
      [index * 4 - 6 + side, height + 1.1, 12], [index * 4 - 6 + side, height, 14]], .24)
    for (const edge of [-1, 1]) {
      box(parent, ivory, [edge * 33, height - 2.75, side * 8.7], [4.5, 4.2, 3.6], .32)
    }
  }
  print(parent, `CWM  /  ${'ABCD'[index]}`, [-center, height + .69, -1], 16, '#164550')
}

function rails(parent) {
  for (const side of [-1, 1]) {
    box(parent, steel, [side * 33, 1.5, 0], [8, 3, 28], .6)
    for (const edge of [-1, 1]) box(parent, black, [side * 33, 3.15, edge * 8.7], [6, .3, 5])
  }
  box(parent, pcb, [0, 1, 14], [74, 1.4, 6], .4)
  plug(parent, [0, -.5, 14], 8)
}

function cassette(root, ports, alternating) {
  const roles = ['Drive', 'Boundary', 'Sense', 'Expansion']
  const details = ['Excites the coupled stack. Reverse A and C to check reciprocity.',
    'Change the electrical load on this port to test whether the A to C response changes.',
    'Independent pickup. Compare against the electrical reference and disconnected controls.',
    'Fourth bidirectional port for the later geometry comparison, not required for the pilot.']
  for (let index = ports - 1; index >= 0; index--) {
    const part = layer(root, `${'ABCD'[index]} / ${roles[index]}`, [orange, gold, cyan, green][index],
      details[index] + ' One brass-backed PZT per slide. Lead ends shown at the edge; final harness routing is open.', (index + 1) * 10)
    slide(part, index, alternating, 8 + index * 5.5)
  }
  rails(layer(root, 'Rails & interposer', steel, 'Flat two-rail fixture shown. Supports carry the glass, not the keyed connector. Test the upright single-rail fixture separately.', 0))
}

function motherboard(root, ports, alternating) {
  const stack = layer(root, 'Glass cartridge', cyan, 'Removable passive cassette with one bidirectional piezo per slide. The two rails take the load independently of the connector.', 48)
  const module = new THREE.Group()
  module.position.set(12, 7, -31)
  stack.add(module)
  rails(module)
  for (let index = 0; index < ports; index++) slide(module, index, alternating, 8 + index * 5.5)

  const pico = layer(root, 'Pico timing', green, 'RP2040 Pico supplies shared timing and sequence control. Its multiplexed ADC is not a simultaneous multi-channel recorder.', 22)
  box(pico, green, [-57, 6, 0], [22, 1.5, 51], .6)
  for (const side of [-1, 1]) {
    box(pico, black, [-57 + side * 9, 3.65, 0], [2.6, 3.3, 50])
    for (let pin = 0; pin < 20; pin++) {
      const pos = [-57 + side * 9, 6.8, (pin - 9.5) * 2.54]
      disc(pico, solder, pos, .94, .25)
      box(pico, gold, [pos[0], 7.45, pos[2]], [.6, 1.3, .6])
    }
  }
  chip(pico, [-57, 7.68, 0], [9, 1.8, 9], 10, 'RP2040')
  chip(pico, [-57, 7.5, -10], [5, 1.4, 6], 4)
  box(pico, solder, [-57, 8.5, 23], [9, 3.6, 8], .55)
  box(pico, black, [-57, 8.5, 27.05], [7.4, 2, .1])
  box(pico, ivory, [-57, 7.6, 13], [4.5, 1.6, 4])
  print(pico, 'PICO', [-57, 6.82, -19], 11)

  const paths = layer(root, 'Port electronics', gold, 'Per populated port: current-limited drive, break-before-make switching, known shunt and protected high-impedance receive path. Packages represent functions, not approved ICs.', 12)
  const output = layer(root, 'Readout & reference', solder, 'Separate buffered receiver outputs plus an electrical reference. Coax jacks illustrate bench access, not a finalized connector specification.', 8)
  const board = layer(root, 'Carrier PCB', pcb, 'Common four-position carrier with a keyed dock. Populate A, B and C for the pilot. Routing, footprints, power distribution and dimensions are illustrative.', 0)
  box(board, pcb, [0, 0, 0], [156, 4, 108], 1.85)
  frame(board, 0x8ab5a3, [0, 2.04, 0], [151, .08, 103], .24)
  print(board, 'CWM', [-53, 2.13, -40], 28)
  print(board, 'GATEWAY   /   04', [-53, 2.13, -32], 30)
  print(board, 'RP2040  /  SYNC', [-57, 2.13, 31], 27)
  print(board, 'PORT MATRIX', [69, 2.13, 6], 29, '#daeee1', quarterTurn)
  plug(board, [12, 3.5, -17], 8)
  for (const side of [-1, 1]) {
    box(board, steel, [12 + side * 33, 4.5, -31], [8, 5, 28], .6)
    for (const end of [-1, 1]) {
      const cx = 71 * side, cz = 47 * end
      disc(board, gold, [cx, 2.2, cz], 4.1, .4)
      disc(board, solder, [cx, 2.7, cz], 2.8, 1)
      box(board, steel, [cx, 3.24, cz], [3.8, .1, .7])
      disc(board, steel, [cx, -5, cz], 3.4, 6)
    }
  }
  for (let index = -1; index < 4; index++) {
    const cx = index * 24 - 18
    const enabled = index < ports
    const label = index < 0 ? 'REF' : 'ABCD'[index]
    print(board, enabled ? label : 'D / NC', [cx, 2.12, 32], enabled ? (index < 0 ? 11 : 4) : 15)
    if (enabled) {
      box(output, black, [cx, 8.4, 43], [14, 12.8, 13], 1)
      for (const [depth, radius, length, color] of [[51, 6.6, 4, solder], [57, 5.4, 9, solder], [61.6, 4.6, .3, black], [61.85, 3.4, .3, ivory], [62.1, 1.3, .5, gold]]) {
        disc(output, color, [cx, 8.4, depth], radius, length).rotation.x = quarterTurn
      }
      disc(output, solder, [cx, 8.4, 56], 1.1, 13).rotation.z = quarterTurn
    }
    if (index === -1) continue
    frame(board, 0x86bcaa, [cx, 2.05, 9], [21, .09, 39], .22)
    for (let track = -3; track <= 3; track++) {
      const tx = cx + track * 2.1
      box(board, 0x28786c, [tx, 2.04, 9], [.46, .08, 37])
      disc(board, gold, [tx, 2.13, -8.5], .48, .2)
      disc(board, gold, [tx, 2.13, 27], .48, .2)
    }
    for (let row = 0; row < 3; row++) {
      const cz = -3 + row * 12
      if (enabled) chip(paths, [cx, 3.35, cz], [8, 2.6, 8], 5, ['SW', 'TX', 'RX'][row])
      else frame(board, ink, [cx, 2.14, cz], [9, .09, 8], .22)
      for (const side of [-1, 1]) {
        for (const step of [-1, 0, 1]) {
          box(board, solder, [cx + side * 7.6, 2.2, cz + step * 2.7], [3, .28, 1.35])
          if (enabled) box(paths, step === 0 ? copper : black, [cx + side * 7.6, 2.62, cz + step * 2.7], [1.9, .8, 1.36])
        }
      }
    }
  }
  for (let pin = 0; pin < 6; pin++) {
    const cx = 55 + (pin % 2) * 9, cz = -38 + Math.floor(pin / 2) * 10
    disc(board, black, [cx, 6, cz], 3.5, 8)
    disc(board, solder, [cx, 10.1, cz], 3.2, .25)
    box(board, steel, [cx, 10.28, cz], [4, .12, .3])
  }
  for (let index = 0; index < 14; index++) {
    const cz = -10 + index * 2.8
    box(board, 0x338275, [-37, 2.07, cz], [11, .12, .5])
    disc(board, gold, [-32, 2.15, cz], .6, .24)
  }
}

function mems(root) {
  const lid = layer(root, 'Thermal enclosure', steel, 'Cutaway of the outer insulating enclosure and radiation shield. This is separate from the low-pressure resonator cavity. Walls are sectioned for visibility.', 104)
  frame(lid, steel, [0, 35, 0], [116, 5, 86], 9)
  frame(lid, solder, [0, 32, 0], [102, 2, 72], 4)
  frame(lid, gold, [0, 37.6, 0], [102, .25, 72], .65)
  print(lid, 'CWM   /   THERMAL SHIELD', [0, 37.6, 39], 51)
  for (const side of [-1, 1]) {
    for (const end of [-1, 1]) {
      disc(lid, solder, [side * 53, 37.8, end * 38], 2.7, .76)
      box(lid, steel, [side * 53, 38.2, end * 38], [3.5, .18, .6]).rotation.y = .7
    }
  }

  const cap = layer(root, 'Vacuum cap', cyan, 'An illustrative glass cap, perimeter seal, getter and electrical vias enclose the resonators. Hermeticity, pressure and hold time need qualification.', 81)
  glass(cap, [0, 26.5, 0], [62, 2.2, 46])
  frame(cap, 0x69b9c2, [0, 22.7, 0], [62, 5.4, 46], 2.1)
  frame(cap, gold, [0, 20, 0], [62, .45, 46], 2.2)
  box(cap, steel, [0, 25.1, -18], [26, .5, 3])
  for (const side of [-1, 1]) {
    for (let pad = -3; pad <= 3; pad++) disc(cap, gold, [side * 29.9, 23.85, pad * 5], .73, 7.8)
  }

  const die = layer(root, 'Acoustic die', pcb, 'One candidate: lithographic beams across recessed cavities with piezoelectric film, electrodes and patterned anchors. Count, scale and metallization are illustrative; no frequency or performance is implied.', 56)
  box(die, 0x174658, [0, 18.6, 0], [66, 2.6, 50], .5)
  frame(die, gold, [0, 19.95, 0], [62, .2, 46], 1.8)
  for (const side of [-1, 1]) {
    for (let row = -3; row <= 3; row++) {
      const center = side * 13.6, depth = row * 5
      box(die, 0x081824, [center, 19.95, depth], [22.4, .2, 4.2], .1)
      for (const end of [-1, 1]) {
        box(die, steel, [center + end * 10.5, 20.6, depth], [2, 1.3, 3.6])
        box(die, gold, [center + end * 10, 21.67, depth], [2.8, .38, 2.5])
      }
      box(die, solder, [center, 21.33, depth], [21.5, .6, 2.1])
      box(die, cyan, [center, 21.7, depth], [16, .22, 1.88])
      box(die, gold, [center, 21.89, depth], [18.5, .22, 1.1])
      box(die, gold, [side * 27.1, 20.09, depth], [4.2, .24, .7])
    }
  }
  print(die, 'MEMS   /   ACOUSTIC ARRAY', [0, 20.1, 19], 28)

  const carrier = layer(root, 'Carrier & leads', ivory, 'Ceramic carrier and signal leads with thermal anchoring between the warm feedthrough and the package. Electrical interfaces are schematic; the cold head is not the signal path.', 32)
  box(carrier, ivory, [0, 15.6, 0], [79, 3.4, 57], .85)
  box(carrier, steel, [0, 17.22, 0], [67, .15, 51])
  for (const side of [-1, 1]) {
    for (let pin = -3; pin <= 3; pin++) {
      const depth = pin * 5
      box(carrier, gold, [side * 36, 17.43, depth], [4.2, .28, 2.5])
      wire(carrier, gold, [[side * 36, 17.5, depth], [side * 35, 24, depth], [side * 32, 29, depth], [side * 29.9, 27.8, depth]], .22)
      wire(carrier, copper, [[side * 38, 17.4, depth], [side * 43, 18.6, depth], [side * 46, 12, depth], [side * 52, 9, depth]], .3)
    }
    box(carrier, gold, [side * 46, 11, 0], [4, 2, 36], .4)
    box(carrier, steel, [side * 46, 12.5, 0], [3, 1, 36], .3)
  }

  const stage = layer(root, 'Cold stage', copper, 'Copper spreader, device thermometer and a dedicated thermal link to an external refrigerator (not shown). Verify temperature on the die under load. A sealed cap alone cannot maintain cooling.', 14)
  box(stage, copper, [0, 10.9, 0], [86, 6, 69], 1.5)
  box(stage, gold, [0, 13.89, 0], [78, .15, 56])
  chip(stage, [24, 14.9, 31], [9, 2, 4], 3, 'TEMP')
  for (const side of [-1, 1]) {
    for (const end of [-1, 1]) disc(stage, solder, [side * 39, 14.1, end * 31], 2.1, .75)
  }
  for (let stripe = -5; stripe <= 5; stripe++) {
    wire(stage, copper, [[stripe * 1.8, 10, 33], [stripe * 1.8, 10, 40], [stripe * 1.8, 8, 48], [stripe * 1.8, 8, 54]], .78)
  }
  box(stage, copper, [0, 8, 56], [25, 7, 9], 1)
  print(stage, 'COLD', [0, 11.55, 56], 12)

  const dock = layer(root, 'Warm dock', black, 'Motherboard-facing socket and electrical feedthroughs on the outer base. Insulated supports limit the solid heat path. Not a self-cooling or hot-swappable card.', 0)
  box(dock, steel, [0, 0, 0], [116, 6, 86], 2)
  box(dock, black, [0, 3.2, 0], [104, .5, 76], .25)
  frame(dock, solder, [0, 3.6, 0], [114, 1.3, 84], 2)
  for (const side of [-1, 1]) {
    for (const end of [-1, 1]) disc(dock, ivory, [side * 39, 5.65, end * 31], 2.5, 4.5)
    box(dock, pcb, [side * 59, 5, 0], [23, 3, 41], .6)
    box(dock, black, [side * 52, 7.5, 0], [5, 3, 39], .45)
    for (let pin = -3; pin <= 3; pin++) {
      disc(dock, gold, [side * 52, 9, pin * 5], .92, .5)
      box(dock, gold, [side * 62.5, 6.65, pin * 5], [15, .3, 2.8])
    }
  }
}

export function assembly(view, ports, alternating) {
  const root = new THREE.Group()
  root.name = view
  if (view === 'board') motherboard(root, ports, alternating)
  if (view === 'cartridge') cassette(root, ports, alternating)
  if (view === 'mems') mems(root)
  return root
}