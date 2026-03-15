import { useState } from "react";
import UserSelector from "./components/UserSelector";
import Feed from "./components/Feed";
import DebugPanel from "./components/DebugPanel";

const DEFAULT_SIGNAL_WEIGHTS = {
  like: 3.0,
  share: 5.0,
  save: 3.0,
  skip: -0.5,
  impression: 0.0,
  view: 0.0,
  not_interested: -2.0,
};

function App() {
  const [userId, setUserId] = useState(null);
  const [elasticity, setElasticity] = useState(70);
  const [batchSize, setBatchSize] = useState(6);
  const [signalWeights, setSignalWeights] = useState(DEFAULT_SIGNAL_WEIGHTS);

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      <header className="sticky top-0 z-50 bg-gray-950/95 backdrop-blur border-b border-gray-800 px-6 py-3">
        <div className="flex items-center justify-between max-w-7xl mx-auto">
          <h1 className="text-lg font-bold">Feed Personalizado</h1>
          <UserSelector
            selectedUserId={userId}
            onSelectUser={setUserId}
          />
        </div>
      </header>

      <div className="max-w-7xl mx-auto flex">
        {/* Feed (left, scrollable) */}
        <main className="flex-1 p-4 min-w-0">
          <Feed
            userId={userId}
            elasticity={elasticity}
            batchSize={batchSize}
            signalWeights={signalWeights}
          />
        </main>

        {/* Debug Panel (right, fixed) */}
        <aside className="w-80 shrink-0 border-l border-gray-800 sticky top-14 h-[calc(100vh-3.5rem)] overflow-y-auto hidden lg:block">
          <DebugPanel
            userId={userId}
            elasticity={elasticity}
            onElasticityChange={setElasticity}
            batchSize={batchSize}
            onBatchSizeChange={setBatchSize}
            signalWeights={signalWeights}
            onSignalWeightsChange={setSignalWeights}
          />
        </aside>
      </div>
    </div>
  );
}

export default App;
