import React, { useEffect, useState } from "react";
import Highcharts from "highcharts";
import HighchartsReact from "highcharts-react-official";

const ScatterWithImages = () => {
  const [options, setOptions] = useState({});

  useEffect(() => {
    fetch("/data/core_samples_plus.json")
      .then((res) => res.json())
      .then((data) => {
        const seriesData = data.map((d) => ({
          x: parseFloat(d.UMAP_X),
          y: parseFloat(d.UMAP_Y),
          marker: {
            symbol: `url(${d.ImageKey})`,
            width: 100,
            height: 100,
          },
          name: d.DataSource,
        }));

        setOptions({
          chart: {
            type: "scatter",
            zoomType: "xy",
            height: "800",
            width: "1400",
          },
          title: {
            text: "UMAP Scatter with Images",
          },
          xAxis: {
            title: { text: "UMAP X" },
          },
          yAxis: {
            title: { text: "UMAP Y" },
          },
          tooltip: {
            useHTML: true,
            formatter: function () {
              const imageUrl = this.point?.marker?.symbol?.slice(4, -1) || "";
              return `<b>${this.point.name}</b><br/>(${this.x}, ${this.y})<br/>${imageUrl}`;
            },
          },
          series: [
            {
              data: seriesData,
              showInLegend: false,
            },
          ],
        });
      });
  }, []);

  return (
    <div style={{ width: "100vw", height: "100vh" }}>
      <HighchartsReact
        highcharts={Highcharts}
        options={options}
        containerProps={{ style: { height: "100%", width: "100%" , overflow: "hidden"} }}
      />
    </div>
  );
};

export default ScatterWithImages;