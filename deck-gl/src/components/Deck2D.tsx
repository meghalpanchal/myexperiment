import React, { useMemo, useState, useEffect, useCallback } from 'react';
import DeckGL from '@deck.gl/react';
import { IconLayer } from '@deck.gl/layers';
import { OrthographicView, type OrthographicViewState } from '@deck.gl/core';

// Types for incoming JSON rows
type CoreRow = {
    'Depth From (m)': number;
    'DepthTo (m)': number;
    ImageKey: string;
    UMAP_X: number;
    UMAP_Y: number;
};

// Datum used by IconLayer
type ImgPoint = {
    position: [number, number]; // [midDepth, UMAP_Y]
    icon: string;
    size: number;
    tooltip: string;
};

// projection helpers for OrthographicView
const pxPerUnit = (zoom: number) => Math.pow(2, zoom);
const projectX = (x: number, targetX: number, zoom: number, width: number) => width / 2 + (x - targetX) * pxPerUnit(zoom);
const projectY = (y: number, targetY: number, zoom: number, height: number) => height / 2 - (y - targetY) * pxPerUnit(zoom);

function computeInitialView(data: ImgPoint[]) {
    if (!data.length) return { target: [0, 0, 0], zoom: 0 };
    const xs = data.map(d => d.position[0]);
    const ys = data.map(d => d.position[1]);
    const minX = Math.min(...xs), maxX = Math.max(...xs);
    const minY = Math.min(...ys), maxY = Math.max(...ys);
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    const zoom = 3;
    return { target: [cx, cy, 0], zoom };
}

const WIDTH = 1600;
const HEIGHT = 800;

const ImageScatter2D: React.FC = () => {
    const [rows, setRows] = useState<CoreRow[]>([]);
    const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);
    const [viewState, setViewState] = useState<unknown>({ target: [0, 0, 0], zoom: 0 });

    // Load JSON from public
    useEffect(() => {
        fetch('/data/core_samples_plus.json')
            .then(r => r.json())
            .then((arr: unknown[]) => {
                const cleaned = (arr as Record<string, unknown>[]).map(r => ({
                    'Depth From (m)': Number(r['Depth From (m)']),
                    'DepthTo (m)': Number(r['DepthTo (m)']),
                    ImageKey: String(r['ImageKey']),
                    UMAP_X: Number(r['UMAP_X']),
                    UMAP_Y: Number(r['UMAP_Y'])
                })) as CoreRow[];
                setRows(cleaned);
            });
    }, []);

    const data: ImgPoint[] = useMemo(() => {
        return rows.map(r => {
            const midDepth = (r['Depth From (m)'] + r['DepthTo (m)']) / 2;
            return {
                position: [midDepth, r.UMAP_Y] as [number, number], // X = mid depth, Y = UMAP_Y
                icon: `/${r.ImageKey}`, // e.g., /core-images/img-1.jpg
                size: 48,
                tooltip:
                    `${r.ImageKey} | X=${midDepth.toFixed(3)}m | Y=${r.UMAP_Y.toFixed(3)} (UMAP_Y)`
            };
        });
    }, [rows]);

    useEffect(() => {
        if (data.length) {
            setViewState((vs: Record<string, unknown>) => ({ ...(vs || {}), ...computeInitialView(data) }));
        }
    }, [data]);

    const onViewStateChange = useCallback(
        ({ viewState }: { viewState: unknown }) => setViewState(viewState),
        []
    );

    const layer = useMemo(() => {
        return new IconLayer<ImgPoint>({
            id: 'image-icons',
            data,
            pickable: true,
            billboard: true,
            getPosition: d => d.position,
            getSize: d => d.size,
            sizeUnits: 'pixels',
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

    // derive ticks from current view
    const { target, zoom } = viewState as { target: [number, number]; zoom: number };
    const tx = target[0];
    const ty = target[1];

    // choose tick spacing (tune as needed)
    const xStep = 5;   // meters of mid depth per tick
    const yStep = 5;   // UMAP_Y units per tick

    const unitsPerPx = 1 / Math.pow(2, zoom);
    const xHalfSpan = (WIDTH / 2) * unitsPerPx;
    const yHalfSpan = (HEIGHT / 2) * unitsPerPx;

    const xMin = Math.floor((tx - xHalfSpan) / xStep) * xStep;
    const xMax = Math.ceil((tx + xHalfSpan) / xStep) * xStep;
    const yMin = Math.floor((ty - yHalfSpan) / yStep) * yStep;
    const yMax = Math.ceil((ty + yHalfSpan) / yStep) * yStep;
    

    const xTicks: number[] = [];
    for (let x = xMin; x <= xMax; x += xStep) xTicks.push(x);
    const yTicks: number[] = [];
    for (let y = yMin; y <= yMax; y += yStep) yTicks.push(y);


    return (
        <div style={{ position: 'relative', width: `${WIDTH}px`, height: `${HEIGHT}px`, }}>
            <DeckGL views={new OrthographicView({ id: 'ortho' })} viewState={viewState as OrthographicViewState} controller={{ dragPan: true, scrollZoom: true, doubleClickZoom: false, keyboard: false, touchZoom: true }} onViewStateChange={onViewStateChange} width={WIDTH} height={HEIGHT} layers={[layer]} />
            {/* Simple axes overlay: X=mid depth (bottom), Y=UMAP_Y (left) */}
            <svg width={WIDTH} height={HEIGHT + '40px'} style={{ position: 'absolute', left: 0, top: 0, pointerEvents: 'none' }}>
                <g>
                    {/* axes lines */}
                    <line x1={0} y1={HEIGHT - 20} x2={WIDTH} y2={HEIGHT - 20} stroke="#333" strokeWidth="2" />
                    <line x1={40} y1={0} x2={40} y2={HEIGHT} stroke="#333" strokeWidth="2" />

                    {/* X ticks and labels */}
                    {xTicks.map((x) => {
                        const sx = projectX(x, tx, zoom, WIDTH);
                        return (
                            <g key={`xtick-${x}`}>
                                <line x1={sx} y1={HEIGHT - 20} x2={sx} y2={HEIGHT - 14} stroke="#333" />
                                <text x={sx} y={HEIGHT - 2} textAnchor="middle" fontSize="10" fill="#333">
                                    {x.toFixed(0)}
                                </text>
                            </g>
                        );
                    })}

                    {/* Y ticks and labels */}
                    {yTicks.map((y) => {
                        const sy = projectY(y, ty, zoom, HEIGHT);
                        return (
                            <g key={`ytick-${y}`}>
                                <line x1={34} y1={sy} x2={40} y2={sy} stroke="#333" />
                                <text x={30} y={sy + 3} textAnchor="end" fontSize="10" fill="#333">
                                    {y.toFixed(0)}
                                </text>
                            </g>
                        );
                    })}

                    {/* axis titles */}
                    <text x={WIDTH / 2} y={HEIGHT + 20} textAnchor="middle" fontSize="12" fill="#333"> X: mid depth (m) </text>
                    <text x={14} y={HEIGHT / 2} transform={`rotate(-90 14 ${HEIGHT / 2})`} fontSize="12" fill="#333"> Y: UMAP_Y </text>
                </g>

            </svg>

            {hover && (
                <div style={{ position: 'absolute', pointerEvents: 'none', left: hover.x, top: hover.y, transform: 'translate(8px, 8px)', background: 'white', padding: '4px 8px', borderRadius: 4, fontSize: 12, boxShadow: '0 0 5px rgba(0,0,0,0.3)' }}>
                    {hover.text}
                </div>
            )}
        </div>
    );
};

export default ImageScatter2D;
