// 3D viewer for a CadQuery part. Draws each B-rep face and edge as its own object,
// so a click maps straight back to the face / edge / vertex id the backend uses.
import { useEffect, useMemo, useState } from 'react'
import { Canvas, useThree } from '@react-three/fiber'
import { Line, OrbitControls } from '@react-three/drei'
import * as THREE from 'three'

const C = {
  bg: '#ECEBE5', base: '#C9CBC6', hover: '#B7C5DA', label: '#A8BFE3', select: '#2F5D9E',
  edge: '#2E2F32', edgeLabel: '#2F5D9E', point: '#55565A',
}

function Frame({ bounds, frameKey }) {
  const { camera, controls } = useThree()
  useEffect(() => {
    if (!bounds) return
    const lo = new THREE.Vector3(...bounds.min), hi = new THREE.Vector3(...bounds.max)
    const center = lo.clone().add(hi).multiplyScalar(0.5)
    const diag = lo.distanceTo(hi)
    const dir = new THREE.Vector3(0.9, -1.25, 1.05).normalize()
    camera.up.set(0, 0, 1)
    camera.position.copy(center.clone().add(dir.multiplyScalar(diag * 2.2)))
    camera.near = diag / 100; camera.far = diag * 20; camera.updateProjectionMatrix()
    if (controls) { controls.target.copy(center); controls.update() }
  }, [frameKey, controls]) // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

const isClick = (e) => (e.delta ?? 0) < 5
// Shift or Cmd/Ctrl adds to the selection (labels on several faces at once).
const adds = (e) => !!(e.nativeEvent?.shiftKey || e.nativeEvent?.metaKey || e.nativeEvent?.ctrlKey || e.shiftKey || e.metaKey || e.ctrlKey)

// opacity < 1: Ghosted view, like Rhino's: every face shaded but translucent, edges drawn on top.
function Face({ face, color, pickable, onPick, setHover, opacity = 1 }) {
  const geom = useMemo(() => {
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.Float32BufferAttribute(face.positions, 3))
    g.setIndex(face.indices)
    g.computeVertexNormals()
    return g
  }, [face])
  useEffect(() => () => geom.dispose(), [geom])
  const handlers = pickable ? {
    onClick: (e) => { if (!isClick(e)) return; e.stopPropagation(); onPick({ type: 'face', id: face.id }, adds(e)) },
    onPointerOver: (e) => { e.stopPropagation(); setHover({ type: 'face', id: face.id }) },
    onPointerOut: () => setHover(null),
  } : {}
  return (
    <mesh geometry={geom} {...handlers}>
      <meshStandardMaterial color={color} roughness={0.78} metalness={0.02} side={THREE.DoubleSide}
        polygonOffset polygonOffsetFactor={1} polygonOffsetUnits={1}
        transparent={opacity < 1} opacity={opacity} depthWrite={opacity === 1} />
    </mesh>
  )
}

// onTop: drawn over the faces (Ghosted view), so edges behind other faces still show.
function Edge({ edge, style, pickable, onPick, setHover, onTop }) {
  return (
    <group>
      <Line points={edge.points} color={style.color} lineWidth={style.width} transparent opacity={style.opacity}
        depthTest={!onTop} renderOrder={onTop ? 10 : 0} />
      {pickable && (
        <Line points={edge.points} lineWidth={14} transparent opacity={0} depthWrite={false}
          onClick={(e) => { if (!isClick(e)) return; e.stopPropagation(); onPick({ type: 'edge', id: edge.id }, adds(e)) }}
          onPointerOver={(e) => { e.stopPropagation(); setHover({ type: 'edge', id: edge.id }) }}
          onPointerOut={() => setHover(null)} />
      )}
    </group>
  )
}

/**
 * props:
 *  mesh        payload from /api/build
 *  mode        'view' | 'face' | 'edge' | 'point'   (what a click selects)
 *  faceColors  {faceId: '#hex'} issue colors (view mode)
 *  labeled     {face:Set, edge:Set, point:Set} entities that carry design intent
 *  selected    {type, id} | null
 *  also        [{type, id}] more selected entities (shift-click)
 *  onPick      ({type,id}, additive) => void
 *  ghostable   show the Ghosted toggle (default; every viewer has it). Ghosted works like Rhino's display mode:
 *              every face shaded at about half opacity (coloured ones a little stronger) and all edges drawn on
 *              top, so hidden faces and edges (an undercut's groove, a deep slot's floor) can be read
 */
export default function PartViewer({ mesh, mode = 'view', faceColors = {}, labeled, selected, also = [], onPick = () => {},
  frameKey, height = 440, children, loading, showLabels = true, ghostable = true }) {
  const [ghost, setGhost] = useState(false)
  const [hover, setHover] = useState(null)
  useEffect(() => { document.body.style.cursor = hover ? 'pointer' : 'auto' }, [hover])
  useEffect(() => setHover(null), [mode, mesh])
  const lab = labeled || { face: new Set(), edge: new Set(), point: new Set() }
  const isSel = (t, id) => (selected && selected.type === t && selected.id === id) || also.some((x) => x.type === t && x.id === id)
  const isHov = (t, id) => hover && hover.type === t && hover.id === id
  const pickFaces = mode === 'face' || mode === 'view'
  const diag = mesh ? new THREE.Vector3(...mesh.bounds.min).distanceTo(new THREE.Vector3(...mesh.bounds.max)) : 100

  const faceColor = (id) => {
    if (isSel('face', id)) return C.select
    if (faceColors[id]) return faceColors[id]
    if (isHov('face', id) && mode !== 'view') return C.hover
    if (showLabels && lab.face.has(id)) return C.label
    if (isHov('face', id)) return '#BDC1C0'
    return C.base
  }
  const edgeStyle = (id) => {
    if (isSel('edge', id)) return { color: C.select, width: 4, opacity: 1 }
    if (isHov('edge', id)) return { color: C.select, width: 3, opacity: 0.85 }
    if (showLabels && lab.edge.has(id)) return { color: C.edgeLabel, width: 2.6, opacity: 1 }
    return { color: C.edge, width: 1, opacity: mode === 'edge' || ghost ? 0.8 : 0.5 }
  }

  return (
    <div className="viewer" style={{ height }}>
      {mesh && (
        <Canvas camera={{ fov: 30, up: [0, 0, 1], position: [100, -140, 120] }} dpr={[1, 2]}
          raycaster={{ params: { Line: { threshold: 0.5 }, Points: { threshold: 0.5 } } }}>
          <color attach="background" args={[C.bg]} />
          <ambientLight intensity={0.55} />
          <hemisphereLight args={['#ffffff', '#b9b6ab', 0.55]} />
          <directionalLight position={[diag, -diag * 1.4, diag * 1.8]} intensity={1.5} />
          <directionalLight position={[-diag, diag, diag * 0.4]} intensity={0.35} />
          <OrbitControls makeDefault enableDamping dampingFactor={0.12} />
          <Frame bounds={mesh.bounds} frameKey={frameKey} />
          {mesh.faces.map((f) => (
            <Face key={f.id} face={f} color={faceColor(f.id)} pickable={pickFaces} onPick={onPick} setHover={setHover}
              opacity={!ghost ? 1 : [C.base, C.hover, '#BDC1C0'].includes(faceColor(f.id)) ? 0.4 : 0.7} />
          ))}
          {mesh.edges.map((e) => (
            <Edge key={e.id} edge={e} style={edgeStyle(e.id)} pickable={mode === 'edge'} onPick={onPick} setHover={setHover} onTop={ghost} />
          ))}
          {(mode === 'point' || (showLabels && lab.point.size > 0)) && mesh.vertices.map((v) => {
            const on = isSel('point', v.id), hv = isHov('point', v.id), tagged = lab.point.has(v.id)
            if (mode !== 'point' && !tagged) return null
            return (
              <mesh key={v.id} position={v.fp.center}
                onClick={mode === 'point' ? (e) => { if (!isClick(e)) return; e.stopPropagation(); onPick({ type: 'point', id: v.id }, adds(e)) } : undefined}
                onPointerOver={mode === 'point' ? (e) => { e.stopPropagation(); setHover({ type: 'point', id: v.id }) } : undefined}
                onPointerOut={mode === 'point' ? () => setHover(null) : undefined}>
                <sphereGeometry args={[diag * (on || hv ? 0.011 : 0.007), 16, 12]} />
                <meshStandardMaterial color={on || hv || tagged ? C.select : C.point} />
              </mesh>
            )
          })}
        </Canvas>
      )}
      {!mesh && !loading && <div className="empty-v">Build the part to see it here.</div>}
      {loading && <div className="loading">Building part…</div>}
      {ghostable && mesh && (
        <button className={`btn small ghost-btn ${ghost ? 'on' : ''}`} aria-pressed={ghost} onClick={() => setGhost(!ghost)}
          title="Ghosted view: faces shaded half-transparent with every edge drawn, so hidden features (grooves, deep floors) show">
          {ghost ? 'Ghosted: on' : 'Ghosted'}</button>
      )}
      {children}
    </div>
  )
}
