import { Canvas, useFrame, useLoader, useThree } from '@react-three/fiber'
import { useLayoutEffect, useMemo, useRef } from 'react'
import { Group, MathUtils, OrthographicCamera, type Mesh } from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js'
import modelUrl from 'open-anatomy-3d/models/anatomy-male.glb?url'
import type { Layer, PainLocation } from './HealthMap'
import { fitModel, type View } from './modelView'

type Props = {
  view: View
  locations: PainLocation[]
  reducedMotion: boolean
  layer: Layer
}

const colors: Record<string, string> = {
  heart: '#b2252f', lung_l: '#edaaa1', lung_r: '#edaaa1', liver: '#954039',
  brain: '#ddafa1', cerebellum: '#d8a295', stomach: '#d8876f', colon: '#ba7965',
  small_intestine: '#f2ba9a', spleen: '#8d3e53', trachea: '#e8d2b6',
  kidney_l: '#a04e41', kidney_r: '#a04e41', gallbladder: '#789558',
}

function tint(name: string, group: string) {
  if (group === 'skeleton') return '#efe3c9'
  if (group === 'vessels') return name.startsWith('veins') || name.startsWith('vena_') ? '#3977ac' : '#d92734'
  return colors[name] ?? '#ce8a72'
}

function Anatomy({ view, locations, reducedMotion, layer }: Props) {
  const model = useLoader(GLTFLoader, modelUrl, loader => loader.setMeshoptDecoder(MeshoptDecoder))
  const body = useRef<Group>(null)
  const initial = useRef(true)
  const halos = useRef(new Map<string, Mesh>())
  const requestFrame = useThree(state => state.invalidate)

  // A demand-rendered canvas needs a new frame even for camera-only changes.
  useLayoutEffect(() => {
    requestFrame()
  }, [requestFrame, view.angle, view.zoom, view.center, view.widthScale, reducedMotion, layer])
  const parts = useMemo(() => {
    const result: { mesh: Mesh; system: string }[] = []
    model.scene.traverse(object => {
      if (!(object as Mesh).isMesh) return
      const system = object.parent?.name ?? ''
      if (['skeleton', 'organs', 'vessels'].includes(system)) result.push({ mesh: object as Mesh, system })
    })
    return result
  }, [model])

  useFrame(({ camera, invalidate, size, clock }, delta) => {
    for (const halo of halos.current.values()) {
      halo.scale.setScalar(reducedMotion ? 1 : 1 + .22 * Math.sin(clock.elapsedTime * 4))
    }
    if (!reducedMotion && halos.current.size) invalidate()
    if (!body.current) return
    const lens = camera as OrthographicCamera
    const rotation = body.current.rotation
    const angle = Math.atan2(Math.sin(view.angle - rotation.y), Math.cos(view.angle - rotation.y))
    const targetY = view.center * Math.max(0, 1 - 1 / view.zoom)
    const widthScale = view.widthScale ?? 1
    const targetZoom = view.zoom * fitModel(size.width, size.height, widthScale)
    const blend = reducedMotion || initial.current ? 1 : 1 - Math.exp(-9 * Math.min(delta, .05))
    rotation.y += angle * blend
    lens.position.y = MathUtils.lerp(lens.position.y, targetY, blend)
    lens.zoom = MathUtils.lerp(lens.zoom, targetZoom, blend)
    // Frame the model in the projection, before WebGL rasterizes the scene.
    lens.left = -size.width / (2 * widthScale)
    lens.right = -lens.left
    lens.updateProjectionMatrix()
    initial.current = false
    if (!reducedMotion && (Math.abs(angle) > .001 || Math.abs(lens.zoom - targetZoom) > .01 || Math.abs(lens.position.y - targetY) > .001)) invalidate()
  })

  return <>
    <hemisphereLight args={['#fffaf2', '#b8947b', 1.3]} />
    <directionalLight position={[-3, 5, 4]} intensity={2.25} />
    <directionalLight position={[2, 4, -4]} intensity={3.8} color="#ffd8aa" />
    <directionalLight position={[3, -2, 2]} intensity={.65} />
    <group ref={body}>
      <group position={[0, -.86, 0]}>
        {parts.map(({ mesh, system }) => {
          if (layer !== 'all' && layer !== system) return null
          const transparent = layer === 'all' && (mesh.name.startsWith('ribs_') || mesh.name === 'sternum')
          return <mesh key={mesh.name} position={mesh.position} scale={mesh.scale} geometry={mesh.geometry}>
            <meshStandardMaterial color={tint(mesh.name, system)} roughness={system === 'vessels' ? .37 : .55}
              transparent={transparent} opacity={transparent ? .42 : 1} depthWrite={!transparent} />
          </mesh>
        })}
        {locations.map(({ region, point }) => <group key={region} position={point}>
          <mesh renderOrder={5}>
            <sphereGeometry args={[.018, 20, 16]} />
            <meshBasicMaterial color="#ec3e17" depthTest={false} depthWrite={false} />
          </mesh>
          <mesh renderOrder={4} ref={mesh => {
            if (mesh) halos.current.set(region, mesh)
            else halos.current.delete(region)
          }}>
            <sphereGeometry args={[.033, 20, 16]} />
            <meshBasicMaterial color="#ffb071" depthTest={false} transparent opacity={.45} depthWrite={false} />
          </mesh>
        </group>)}
      </group>
    </group>
  </>
}

export default function BodyViewer(props: Props) {
  return <Canvas orthographic camera={{ position: [0, 0, 4], near: .1, far: 10 }}
    dpr={props.view.widthScale ? [2, 2.5] : [1, 1.75]} frameloop="demand" gl={{ antialias: true, alpha: true }}
    fallback={<p>3D view requires WebGL.</p>}>
    <Anatomy {...props} />
  </Canvas>
}
