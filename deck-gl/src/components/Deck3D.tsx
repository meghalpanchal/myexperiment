import React, { useEffect, useMemo, useState, useCallback } from 'react';
import DeckGL from '@deck.gl/react';
import { IconLayer } from '@deck.gl/layers';
import { OrbitView, type OrbitViewState } from '@deck.gl/core';

// Incoming JSON row
type CoreRow = {
  'Depth From (m)': number;
  'DepthTo (m)': number;
  ImageKey: string;
  UMAP_X: number;
  UMAP_Y: number;
  UMAP_Z: number; // CHANGED: ensure present
};

// Layer datum
type ImgPoint3D = {
  position: [number, number, number]; // [Depth From, DepthTo, UMAP_Z]
  icon: string;
  size: number;
  tooltip: string;
};

const WIDTH = 1600;
const HEIGHT = 800;

// Compute an initial Orbit view centered on data extent
function computeInitialOrbitView(data: ImgPoint3D[]): Partial<OrbitViewState> {
  if (!data.length) {
    return { target: [0, 0, 0], rotationX: 30, rotationOrbit: 0, zoom: 0 };
  }
  const xs = data.map(d => d.position[0]);
  const ys = data.map(d => d.position[1]);
  const zs = data.map(d => d.position[2]);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const minZ = Math.min(...zs), maxZ = Math.max(...zs);
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;
  const cz = (minZ + maxZ) / 2;
  const span = Math.max(maxX - minX, maxY - minY, maxZ - minZ) || 1;
  const zoom = Math.log2(800 / span); // heuristic
  return { target: [cx, cy, cz], rotationX: 35, rotationOrbit: -30, zoom };
}

const ImageScatter3D: React.FC = () => {
  const [rows, setRows] = useState<CoreRow[]>([]);
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);
  const [viewState, setViewState] = useState<OrbitViewState>({
    target: [0, 0, 0],
    rotationX: 30,
    rotationOrbit: 0,
    zoom: 0
  });

  // Load JSON (same path as 2D component)
  useEffect(() => {
    fetch('/data/core_samples_plus.json')
      .then(r => r.json())
      .then((arr: never[]) => {
        const cleaned = arr.map(r => ({
          'Depth From (m)': Number(r['Depth From (m)']),
          'DepthTo (m)': Number(r['DepthTo (m)']),
          ImageKey: String(r['ImageKey']),
          UMAP_X: Number(r['UMAP_X']),
          UMAP_Y: Number(r['UMAP_Y']),
          UMAP_Z: Number(r['UMAP_Z']) // CHANGED
        })) as CoreRow[];
        setRows(cleaned);
      });
  }, []);

    const data: ImgPoint3D[] = useMemo(() => {
        const scaleX = 100; // adjust as needed
        const scaleY = 100;
        const scaleZ = 100;
    
    return rows.map(r => ({
    //   position: [r['Depth From (m)'], r['DepthTo (m)'], r.UMAP_Z] as [number, number, number],
      position: [r.UMAP_X * scaleX, r.UMAP_Y * scaleY, r.UMAP_Z * scaleZ],
      icon: `/${r.ImageKey}`,
      size: 48,
      tooltip:
        `${r.ImageKey}\nX: Depth From = ${r['Depth From (m)'].toFixed(3)} m\n` +
        `Y: DepthTo = ${r['DepthTo (m)'].toFixed(3)} m\n` +
        `Z: UMAP_Z = ${r.UMAP_Z.toFixed(3)}\n` +
        `UMAP_X=${r.UMAP_X.toFixed(3)}, UMAP_Y=${r.UMAP_Y.toFixed(3)}`
    }));
  }, [rows]);

  // Initialize view after data
  useEffect(() => {
    if (data.length) {
      const init = computeInitialOrbitView(data);
      setViewState(vs => ({ ...vs, ...init }));
    }
  }, [data]);

  const onViewStateChange = useCallback(({ viewState }: { viewState: OrbitViewState }) => {
    setViewState(viewState);
  }, []);

  // IconLayer in 3D with billboards
  const layer = useMemo(() => {
    return new IconLayer<ImgPoint3D>({
      id: 'image-icons-3d',
      data,
      pickable: true,
      billboard: true,
      sizeUnits: 'pixels',
      getSize: d => d.size,
      getPosition: d => d.position,
      getIcon: d => ({
        url: d.icon,
        width: d.size,
        height: d.size,
        anchorX: d.size / 2,
        anchorY: d.size / 2
      }),
      onHover: info => {
        if (info.object) setHover({ x: info.x, y: info.y, text: info.object.tooltip });
        else setHover(null);
      }
    });
  }, [data]);

  return (
    <div style={{ position: 'relative', width: `${WIDTH}px`, height: `${HEIGHT}px` }}>
      <DeckGL
        views={new OrbitView({ id: 'orbit3d' })}
        viewState={viewState}
        controller={{
          dragRotate: true,
          dragPan: true,
          scrollZoom: true,
          doubleClickZoom: false,
          keyboard: false,
          touchRotate: true,
          touchZoom: true
        }}
        onViewStateChange={onViewStateChange}
        width={WIDTH}
        height={HEIGHT}
        layers={[layer]}
      />
      {/* Minimal axis labels (screen-space hints) */}
      <div style={{ position: 'absolute', left: 12, bottom: 10, color: '#333', fontSize: 12, pointerEvents: 'none' }}>
        X: Depth From (m) • Y: DepthTo (m) • Z: UMAP_Z
      </div>
      {hover && (
        <div style={{ position: 'absolute', pointerEvents: 'none', left: hover.x, top: hover.y, transform: 'translate(8px, 8px)', background: 'white', padding: '6px 8px', borderRadius: 4, fontSize: 12, whiteSpace: 'pre', boxShadow: '0 0 5px rgba(0,0,0,0.3)' }} >
            {hover.text}
        </div>
      )}
    </div>
  );
};

export default ImageScatter3D;
