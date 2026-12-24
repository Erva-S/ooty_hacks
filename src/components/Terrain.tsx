import { Canvas, ThreeEvent } from '@react-three/fiber';
import { OrbitControls, Stars } from '@react-three/drei';
import { useEffect, useMemo, useState } from 'react';
import {
  DataTexture,
  LinearFilter,
  PlaneGeometry,
  RGBAFormat,
  SRGBColorSpace,
  Texture,
  TextureLoader,
} from 'three';
import { GRID_SIZE } from '../fixtures/demo';
import { resolveRasterUrl } from '../services/api';
import { useMission } from '../store/mission';

const WORLD_SPAN = 6.4; // 6.4 km = 64 cells * 100m

function getOverlayColor(
  stateVal: number,
  riskVal: number,
  intenVal: number,
  moistVal: number,
  vegVal: number,
  showRisk: boolean,
  showMoisture: boolean,
  showVegetation: boolean,
): [number, number, number, number] {
  if (stateVal === 1) {
    return [255, Math.round(78 + intenVal * 65), 32, 235];
  }
  if (stateVal === 2) {
    return [68, 214, 198, 220];
  }
  if (stateVal === 3) {
    return [44, 28, 24, 215];
  }
  if (showRisk) {
    if (riskVal >= 80) return [235, 68, 44, 175];
    if (riskVal >= 60) return [242, 120, 76, 148];
    if (riskVal >= 38) return [225, 172, 68, 108];
    return [70, 168, 114, 48];
  }
  if (showMoisture) {
    const m = Math.min(1, Math.max(0, moistVal / 90));
    return [48, Math.round(110 + m * 95), Math.round(150 + m * 85), 115];
  }
  if (showVegetation) {
    return [48, Math.round(110 + vegVal * 105), 68, 108];
  }
  return [0, 0, 0, 0];
}

function TerrainMesh({
  onSelectIgnition,
}: {
  onSelectIgnition?: (row: number, col: number) => void;
}) {
  const {
    gisGrid,
    layers,
    scenario,
    frame,
    baselineFrames,
    optimizedFrames,
    selectedCell,
    selectCell,
    pickIgnitionMode,
  } = useMission();

  const activeFrames = scenario === 'baseline' ? baselineFrames : optimizedFrames;
  const currentFrame = activeFrames[Math.min(frame, activeFrames.length - 1)];

  const [satTexture, setSatTexture] = useState<Texture | null>(null);

  useEffect(() => {
    const loader = new TextureLoader();
    let mounted = true;
    const url = resolveRasterUrl(gisGrid.satelliteUrl);
    loader.load(
      url,
      (tex) => {
        if (!mounted) {
          tex.dispose();
          return;
        }
        tex.colorSpace = SRGBColorSpace;
        tex.needsUpdate = true;
        setSatTexture(tex);
      },
      undefined,
      () => {
        if (mounted) setSatTexture(null);
      },
    );
    return () => {
      mounted = false;
    };
  }, [gisGrid.satelliteUrl]);

  const geometry = useMemo(() => {
    const g = new PlaneGeometry(WORLD_SPAN, WORLD_SPAN, GRID_SIZE - 1, GRID_SIZE - 1);
    const p = g.attributes.position;
    const elevScale = layers.elevation ? 1 : 0.12;
    const minE = Math.min(...gisGrid.elevation);
    const maxE = Math.max(...gisGrid.elevation);
    const span = maxE - minE || 1;
    for (let r = 0; r < GRID_SIZE; r++) {
      for (let c = 0; c < GRID_SIZE; c++) {
        const vIdx = r * GRID_SIZE + c;
        const norm = ((gisGrid.elevation[vIdx] ?? minE) - minE) / span;
        p.setZ(vIdx, norm * 1.15 * elevScale);
      }
    }
    g.computeVertexNormals();
    return g;
  }, [gisGrid.elevation, layers.elevation]);

  const overlayTexture = useMemo(() => {
    const data = new Uint8Array(GRID_SIZE * GRID_SIZE * 4);
    for (let r = 0; r < GRID_SIZE; r++) {
      for (let c = 0; c < GRID_SIZE; c++) {
        const idx = r * GRID_SIZE + c;
        // Flip Y for DataTexture bottom-to-top convention on PlaneGeometry
        const texIdx = ((GRID_SIZE - 1 - r) * GRID_SIZE + c) * 4;
        const [R, G, B, A] = getOverlayColor(
          currentFrame?.stateGrid[idx] ?? 0,
          currentFrame?.riskGrid[idx] ?? 20,
          currentFrame?.intensityGrid[idx] ?? 0,
          gisGrid.moisture[idx] ?? 40,
          gisGrid.vegetation[idx] ?? 0.5,
          layers.risk,
          layers.moisture,
          layers.vegetation,
        );
        data[texIdx] = R;
        data[texIdx + 1] = G;
        data[texIdx + 2] = B;
        data[texIdx + 3] = A;
      }
    }
    if (selectedCell) {
      const texIdx = ((GRID_SIZE - 1 - selectedCell.row) * GRID_SIZE + selectedCell.col) * 4;
      data[texIdx] = 248;
      data[texIdx + 1] = 250;
      data[texIdx + 2] = 248;
      data[texIdx + 3] = 255;
    }
    const tex = new DataTexture(data, GRID_SIZE, GRID_SIZE, RGBAFormat);
    tex.magFilter = LinearFilter;
    tex.minFilter = LinearFilter;
    tex.needsUpdate = true;
    return tex;
  }, [gisGrid, currentFrame, layers.risk, layers.moisture, layers.vegetation, selectedCell]);

  const handleTerrainClick = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation();
    const { x, z } = e.point;
    const col = Math.max(0, Math.min(GRID_SIZE - 1, Math.floor(((x + WORLD_SPAN / 2) / WORLD_SPAN) * GRID_SIZE)));
    const row = Math.max(0, Math.min(GRID_SIZE - 1, Math.floor(((z + WORLD_SPAN / 2) / WORLD_SPAN) * GRID_SIZE)));
    if (pickIgnitionMode && onSelectIgnition) {
      onSelectIgnition(row, col);
    } else {
      selectCell({ row, col });
    }
  };

  const minE = Math.min(...gisGrid.elevation);
  const maxE = Math.max(...gisGrid.elevation);
  const elevSpan = maxE - minE || 1;
  const elevScale = layers.elevation ? 1 : 0.12;

  const cellToWorld = (row: number, col: number): [number, number, number] => {
    const x = -WORLD_SPAN / 2 + ((col + 0.5) / GRID_SIZE) * WORLD_SPAN;
    const z = -WORLD_SPAN / 2 + ((row + 0.5) / GRID_SIZE) * WORLD_SPAN;
    const e = gisGrid.elevation[row * GRID_SIZE + col] ?? minE;
    const y = ((e - minE) / elevSpan) * 1.15 * elevScale;
    return [x, y, z];
  };

  return (
    <>
      <color attach="background" args={['#091012']} />
      <fog attach="fog" args={['#091012', 8.5, 19]} />
      <ambientLight intensity={1.35} />
      <directionalLight position={[5, 8, 5]} intensity={2.1} />
      <Stars radius={42} depth={20} count={700} factor={2} fade speed={0.2} />

      <mesh
        geometry={geometry}
        rotation={[-Math.PI / 2, 0, 0]}
        onClick={handleTerrainClick}
      >
        <meshStandardMaterial
          map={layers.satellite ? satTexture : null}
          color={layers.satellite && satTexture ? '#ffffff' : '#35483d'}
          roughness={0.9}
        />
      </mesh>

      <mesh geometry={geometry} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.015, 0]}>
        <meshBasicMaterial map={overlayTexture} transparent opacity={0.92} depthWrite={false} />
      </mesh>

      {layers.grid && <gridHelper args={[WORLD_SPAN, 32, '#5a786e', '#263835']} position={[0, 0.02, 0]} />}

      {layers.units &&
        currentFrame?.resources.map((u) => {
          const [ux, uy, uz] = cellToWorld(u.row, u.col);
          const color =
            u.status === 'DEPLOYED' ? '#f2784c' : u.status === 'COOLDOWN' ? '#e5b254' : '#7ad39c';
          const isAir = u.type.toLowerCase().includes('aerial') || u.type.toLowerCase().includes('drone');
          return (
            <mesh
              key={u.id}
              position={[ux, uy + (isAir ? 0.45 : 0.16), uz]}
              onClick={(e) => {
                e.stopPropagation();
                selectCell({ row: u.row, col: u.col });
              }}
            >
              {isAir ? <octahedronGeometry args={[0.13, 0]} /> : <coneGeometry args={[0.11, 0.28, 6]} />}
              <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.45} />
            </mesh>
          );
        })}

      <OrbitControls enableDamping minDistance={4.2} maxDistance={14} maxPolarAngle={Math.PI / 2.05} />
    </>
  );
}

export default function Terrain({
  onSelectIgnition,
}: {
  onSelectIgnition?: (row: number, col: number) => void;
}) {
  return (
    <div className="terrain" data-testid="terrain-3d-container">
      <Canvas dpr={[1, 1.6]} camera={{ position: [5.4, 5.2, 6.8], fov: 38 }}>
        <TerrainMesh onSelectIgnition={onSelectIgnition} />
      </Canvas>
      <div className="terrain-corner">
        3D DIGITAL TWIN · 64×64 DEM (100M / CELL) <span>·</span> CLICK TERRAIN TO INSPECT
      </div>
    </div>
  );
}
