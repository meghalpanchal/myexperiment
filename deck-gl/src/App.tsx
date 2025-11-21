import './App.css';
import ImageScatter2D from './components/Deck2D';
import ImageScatter3D from './components/Deck3D';
import React, { useState } from 'react';

function App() {
  const [tab, setTab] = useState<'2d' | '3d'>('2d');

  return (
    <div>
       <h2 style={{ textAlign: 'center' }}>Deck.gl</h2>
      <div style={{ display: 'flex', gap: 8, marginBottom: 16, paddingTop: 16, justifyContent: 'center' }}>
       
        <button
          onClick={() => setTab('2d')}
          style={{
            padding: '8px 16px',
            background: tab === '2d' ? '#1976d2' : '#eee',
            color: tab === '2d' ? 'white' : '#333',
            border: 'none',
            borderRadius: 4,
            cursor: 'pointer',
            fontWeight: tab === '2d' ? 'bold' : 'normal'
          }}
        >
          2D View
        </button>
        <button
          onClick={() => setTab('3d')}
          style={{
            padding: '8px 16px',
            background: tab === '3d' ? '#1976d2' : '#eee',
            color: tab === '3d' ? 'white' : '#333',
            border: 'none',
            borderRadius: 4,
            cursor: 'pointer',
            fontWeight: tab === '3d' ? 'bold' : 'normal'
          }}
        >
          3D View
        </button>
      </div>
      <div>
        {tab === '2d' ? <ImageScatter2D /> : <ImageScatter3D />}
      </div>
    </div>
  );
}

export default App;
