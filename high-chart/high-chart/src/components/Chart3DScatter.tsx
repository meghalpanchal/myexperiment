import React, { useEffect, useState, useRef } from "react";
import Highcharts from "highcharts";
import HighchartsReact from "highcharts-react-official";
import "highcharts/highcharts-3d";

type Row = {
  UMAP_X: string | number;
  UMAP_Y: string | number;
  UMAP_Z?: string | number;
  ImageKey: string;
  DataSource: string;
};

const ScatterWithImages3D: React.FC = () => {
  const [options, setOptions] = useState<Highcharts.Options>();
  const chartRef = useRef<HighchartsReact.RefObject>(null);

  useEffect(() => {
    let mounted = true;

    fetch("/data/core_samples_plus.json")
      .then((res) => res.json())
      .then((data: Row[]) => {
        if (!mounted) return;

        const seriesData: Highcharts.PointOptionsObject[] = data.map((d) => ({
          x: typeof d.UMAP_X === "string" ? parseFloat(d.UMAP_X) : Number(d.UMAP_X),
          y: typeof d.UMAP_Y === "string" ? parseFloat(d.UMAP_Y) : Number(d.UMAP_Y),
          z:
            d.UMAP_Z !== undefined
              ? typeof d.UMAP_Z === "string"
                ? parseFloat(d.UMAP_Z)
                : Number(d.UMAP_Z)
              : 0,
          marker: {
            symbol: `url(${d.ImageKey})`,
            width: 100,   // image markers: width+height required
            height: 100
          },
          name: d.DataSource
        }));

        setOptions({
          chart: {
            type: "scatter3d",
            height: 800,
            width: 1400,
            options3d: {
              enabled: true,
              alpha: 15,
              beta: 30,
              depth: 800,
              viewDistance: 25,
              frame: {
                bottom: { size: 1, color: "rgba(0,0,0,0.02)" },
                back: { size: 1, color: "rgba(0,0,0,0.04)" },
                side: { size: 1, color: "rgba(0,0,0,0.02)" }
              }
            },
            animation: false
          },
          title: { text: "UMAP Scatter 3D with Images" },
          xAxis: { title: { text: "UMAP X" } },
          yAxis: { title: { text: "UMAP Y" } },
          zAxis: { title: { text: "UMAP Z" } },
          tooltip: {
            useHTML: true,
            pointFormat:
              "<b>{point.name}</b><br/>(x: {point.x}, y: {point.y}, z: {point.z})<br/>{point.marker.symbol}"
          },
          plotOptions: {
            scatter3d: {
              width: 10,
              height: 10,
              depth: 10,
              marker: {
                enabled: true,
                // Default size for image markers; per-point sizes still apply
                width: 100,
                height: 100
              }
            },
            series: {
              turboThreshold: 0
            }
          },
          series: [
            {
              type: "scatter3d",
              data: seriesData,
              showInLegend: false
            }
          ],
          credits: { enabled: false }
        });
      });

    return () => {
      mounted = false;
    };
  }, []);

  // Optional: enable rotation by dragging (mirrors demo)
  useEffect(() => {
    const el = chartRef.current?.chart?.container;
    const chart = chartRef.current?.chart as Highcharts.Chart | undefined;
    if (!el || !chart) return;

    let isDragging = false;
    let startX = 0;
    let startY = 0;
    let startAlpha = 0;
    let startBeta = 0;

    const onMouseDown = (e: MouseEvent) => {
      isDragging = true;
      startX = e.pageX;
      startY = e.pageY;
      startAlpha = chart.options.chart?.options3d?.alpha ?? 0;
      startBeta = chart.options.chart?.options3d?.beta ?? 0;
      e.preventDefault();
    };
    const onMouseMove = (e: MouseEvent) => {
      if (!isDragging) return;
      const sensitivity = 5; // lower is more sensitive
      const newBeta = startBeta + (startX - e.pageX) / sensitivity;
      const newAlpha = startAlpha + (e.pageY - startY) / sensitivity;
      chart.update({ chart: { options3d: { beta: newBeta, alpha: newAlpha } } }, false);
      chart.redraw(false);
    };
    const onMouseUp = () => {
      isDragging = false;
    };

    el.addEventListener("mousedown", onMouseDown);
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      el.removeEventListener("mousedown", onMouseDown);
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, [options]);

  return (
    <div style={{ width: "100vw", height: "100vh" }}>
      <HighchartsReact
        highcharts={Highcharts}
        options={options}
        ref={chartRef as any}
        containerProps={{ style: { height: "100%", width: "100%", overflow: "hidden" } }}
      />
    </div>
  );
};

export default ScatterWithImages3D;
