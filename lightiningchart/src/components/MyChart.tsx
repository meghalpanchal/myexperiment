import React, { useEffect, useRef, useState } from "react";
import { lightningChart, Themes, PointSeries } from "@arction/lcjs";

const LICENSE_KEY = '0002-nxrrSWjrGgpklHJcLkFMLTXK1yZ8LgAe6/aXFBsefZ92SDdKSPWNEtLP6DKeI1rkuxRpuqTXlIRDiq5y0t4eZVZ3qN0/-MEUCIQC9P4kaVTbt2zoWp6CIVNgs7i2CDYkE8lTYyy1B8e1mcwIgewoxrGJhtzFIIDKPOyqpkJAw1f+45uWuzpXJ7hArY5U='// Insert your LightningChart JS key here

interface CoreSample {
  DataSource: string;
  project: string;
  hole: string;
  "Depth From (m)": number;
  "DepthTo (m)": number;
  ImageKey: string;
  UMAP_X: number;
  UMAP_Y: number;
  UMAP_Z: number;
}

const BubbleChart = () => {
  const divRef = useRef(null);
  const [data, setData] = useState<CoreSample[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Fetch data from JSON file
  useEffect(() => {
    const fetchData = async () => {
      try {
        const response = await fetch('/data/core_samples_plus.json');
        if (!response.ok) {
          throw new Error(`Failed to fetch data: ${response.statusText}`);
        }
        const jsonData: CoreSample[] = await response.json();
        console.log('Loaded data:', jsonData.length, 'samples');
        console.log('Sample data:', jsonData.slice(0, 3));
        setData(jsonData);
        setLoading(false);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unknown error occurred');
        setLoading(false);
      }
    };

    fetchData();
  }, []);

  useEffect(() => {
    // Initialize chart only when data is loaded
    if (!divRef.current || loading || error || data.length === 0) return;
    
    const chart = lightningChart({
      license: LICENSE_KEY,
      licenseInformation: {
        appTitle: "LightningChart JS Trial",
        company: "LightningChart Ltd."
      },
    }).ChartXY({ container: divRef.current as HTMLDivElement, theme: Themes.light });

    // Add a single point series for all data
    const pointSeries = chart.addPointSeries();
    
    // Transform all data to chart points
    const points = data.map((sample) => ({
      x: sample.UMAP_X,
      y: sample.UMAP_Y,
      // Store sample data for tooltips/interaction
      sample: sample
    }));
    
    console.log(`Adding ${points.length} points to chart`);
    
    // Add all points to the series
    pointSeries.add(points);
    
    // Style the points
    pointSeries.setPointSize(6);
    
    // Count samples by image type for information
    const imageCounts = data.reduce((counts: { [key: string]: number }, sample) => {
      const imageKey = sample.ImageKey;
      counts[imageKey] = (counts[imageKey] || 0) + 1;
      return counts;
    }, {});
    
    console.log('Image distribution:', imageCounts);
    
    // Add cursor result table to show sample info on hover
    pointSeries.setCursorResultTableFormatter((builder, _series, x, y) => {
      // Find the closest point
      const point = points.find(p => Math.abs(p.x - x) < 0.1 && Math.abs(p.y - y) < 0.1);
      if (point && point.sample) {
        const sample = point.sample as CoreSample;
        return builder
          .addRow('Image:', sample.ImageKey.split('/')[1] || 'Unknown')
          .addRow('Depth:', `${sample["Depth From (m)"]} - ${sample["DepthTo (m)"]} m`)
          .addRow('Hole:', sample.hole)
          .addRow('UMAP X:', x.toFixed(2))
          .addRow('UMAP Y:', y.toFixed(2));
      }
      return builder;
    });
    
    // Set chart title and axis labels
    chart.setTitle(`Lightning Chart JS - Core Samples UMAP Visualization`);
    chart.getDefaultAxisX().setTitle('UMAP X');
    chart.getDefaultAxisY().setTitle('UMAP Y');
    
    // Add legend to show different image types
    const legend = chart.addLegendBox();
    legend.add(chart);

    // Cleanup chart on unmount
    return () => {
      chart.dispose();
    };
  }, [data, loading, error]);

  // Handle loading and error states
  if (loading) {
    return <div style={{ padding: '20px', textAlign: 'center' }}>Loading chart data...</div>;
  }

  if (error) {
    return <div style={{ padding: '20px', textAlign: 'center', color: 'red' }}>Error loading data: {error}</div>;
  }

  if (data.length === 0) {
    return <div style={{ padding: '20px', textAlign: 'center' }}>No data available</div>;
  }

  return <div ref={divRef} style={{ width: "calc(100vw - 50px)", height: "calc(100vh - 50px)" }} />;
};

export default BubbleChart;






