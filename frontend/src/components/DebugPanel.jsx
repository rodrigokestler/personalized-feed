import { useEffect, useState, useCallback, useMemo } from "react";
import { motion } from "framer-motion";
import client from "../api/client";

/* ─── Custom Range Slider ──────────────────────────────────── */
function RangeSlider({ value, min, max, step, onChange, onCommit, thumbColor = "#a855f7", trackColor }) {
  const pct = ((value - min) / (max - min)) * 100;
  const fillColor = trackColor || thumbColor;

  return (
    <div className="relative w-full h-5 flex items-center group">
      {/* Track background */}
      <div className="absolute inset-x-0 h-1.5 bg-gray-700 rounded-full" />
      {/* Track fill */}
      <div
        className="absolute left-0 h-1.5 rounded-full transition-all duration-100"
        style={{ width: `${pct}%`, backgroundColor: fillColor, opacity: 0.7 }}
      />
      {/* Native input (invisible but interactive) */}
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={onChange}
        onMouseUp={onCommit}
        onTouchEnd={onCommit}
        className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-10"
      />
      {/* Custom thumb */}
      <div
        className="absolute w-4 h-4 rounded-full shadow-lg border-2 border-gray-900 pointer-events-none transition-transform duration-100 group-hover:scale-110"
        style={{
          left: `calc(${pct}% - 8px)`,
          backgroundColor: thumbColor,
        }}
      />
    </div>
  );
}

/* ─── Affinity Bar ─────────────────────────────────────────── */
function AffinityBar({ category, score, color, maxScore }) {
  const width = maxScore > 0 ? Math.max(0, (score / maxScore) * 100) : 0;

  return (
    <div className="flex items-center gap-2 text-xs">
      <span className="w-20 text-gray-400 truncate">{category}</span>
      <div className="flex-1 h-4 bg-gray-800 rounded-full overflow-hidden">
        <motion.div
          className="h-full rounded-full"
          style={{ backgroundColor: color }}
          initial={{ width: 0 }}
          animate={{ width: `${Math.min(width, 100)}%` }}
          transition={{ duration: 0.5, ease: "easeOut" }}
        />
      </div>
      <span className="w-12 text-right text-gray-500 font-mono">
        {score.toFixed(1)}
      </span>
    </div>
  );
}

/* ─── Config Slider (labeled) ──────────────────────────────── */
function ConfigSlider({
  label,
  value,
  min,
  max,
  step,
  onChange,
  displayValue,
  leftLabel,
  rightLabel,
  thumbColor = "#a855f7",
}) {
  const [local, setLocal] = useState(value);
  useEffect(() => setLocal(value), [value]);

  return (
    <div className="space-y-1">
      {label && (
        <div className="flex items-center justify-between">
          <span className="text-[11px] text-gray-400">{label}</span>
          <span className="text-[11px] font-mono font-bold text-gray-300">
            {displayValue ?? local}
          </span>
        </div>
      )}
      <div className="flex items-center gap-2">
        {leftLabel && (
          <span className="text-[9px] text-gray-600 w-9 shrink-0">{leftLabel}</span>
        )}
        <RangeSlider
          value={local}
          min={min}
          max={max}
          step={step}
          onChange={(e) => setLocal(parseFloat(e.target.value))}
          onCommit={() => onChange(local)}
          thumbColor={thumbColor}
        />
        {rightLabel && (
          <span className="text-[9px] text-gray-600 w-9 text-right shrink-0">{rightLabel}</span>
        )}
      </div>
    </div>
  );
}

/* ─── Signal Weight Slider ─────────────────────────────────── */
function SignalWeightSlider({ icon, label, value, min, max, step, onChange }) {
  const [local, setLocal] = useState(value);
  useEffect(() => setLocal(value), [value]);

  const isPositive = local > 0;
  const isNegative = local < 0;
  const thumbColor = isPositive ? "#22c55e" : isNegative ? "#ef4444" : "#6b7280";
  const trackColor = isPositive ? "#22c55e" : isNegative ? "#ef4444" : "#374151";

  return (
    <div className="flex items-center gap-2">
      <span className="text-sm w-5 text-center shrink-0">{icon}</span>
      <span className="text-[10px] text-gray-500 w-14 truncate shrink-0">{label}</span>
      <div className="flex-1">
        <RangeSlider
          value={local}
          min={min}
          max={max}
          step={step}
          onChange={(e) => setLocal(parseFloat(e.target.value))}
          onCommit={() => onChange(local)}
          thumbColor={thumbColor}
          trackColor={trackColor}
        />
      </div>
      <span
        className={`text-[11px] font-mono font-bold w-10 text-right shrink-0 ${
          isPositive ? "text-green-400" : isNegative ? "text-red-400" : "text-gray-600"
        }`}
      >
        {local > 0 ? "+" : ""}
        {local.toFixed(1)}
      </span>
    </div>
  );
}

/* ─── Main Debug Panel ─────────────────────────────────────── */
export default function DebugPanel({
  userId,
  elasticity = 70,
  onElasticityChange,
  batchSize = 6,
  onBatchSizeChange,
  signalWeights = {},
  onSignalWeightsChange,
}) {
  const [data, setData] = useState(null);
  const [configOpen, setConfigOpen] = useState(true);
  const [showEffective, setShowEffective] = useState(true);

  useEffect(() => {
    if (!userId) return;

    const poll = async () => {
      try {
        const res = await client.get(`/debug/user/${userId}/affinity`, {
          params: {
            elasticity,
            w_like: signalWeights.like ?? 3.0,
            w_share: signalWeights.share ?? 5.0,
            w_save: signalWeights.save ?? 3.0,
            w_skip: signalWeights.skip ?? -0.5,
            w_impression: signalWeights.impression ?? 0.0,
            w_view: signalWeights.view ?? 0.0,
            w_not_interested: signalWeights.not_interested ?? -2.0,
          },
        });
        setData(res.data);
      } catch {
        // Silent fail on polling
      }
    };

    poll();
    const interval = setInterval(poll, 3000);
    return () => clearInterval(interval);
  }, [userId, elasticity, signalWeights]);

  const updateWeight = useCallback(
    (key, val) => {
      onSignalWeightsChange((prev) => ({ ...prev, [key]: val }));
    },
    [onSignalWeightsChange]
  );

  if (!userId) {
    return (
      <div className="p-4 text-gray-600 text-sm">
        Selecciona un usuario para ver el debug panel
      </div>
    );
  }

  if (!data) {
    return (
      <div className="p-4 text-gray-600 text-sm">Cargando features...</div>
    );
  }

  const maxScore = Math.max(
    1,
    ...data.affinities.map((a) => Math.abs(a.score))
  );

  const elasticityLabel =
    elasticity <= 20
      ? "Muy lento"
      : elasticity <= 40
      ? "Lento"
      : elasticity <= 60
      ? "Moderado"
      : elasticity <= 80
      ? "Rápido"
      : "Instantáneo";

  const elasticityColor =
    elasticity <= 20
      ? "#60a5fa"
      : elasticity <= 40
      ? "#22d3ee"
      : elasticity <= 60
      ? "#facc15"
      : elasticity <= 80
      ? "#fb923c"
      : "#ef4444";

  const elasticityTextColor =
    elasticity <= 20
      ? "text-blue-400"
      : elasticity <= 40
      ? "text-cyan-400"
      : elasticity <= 60
      ? "text-yellow-400"
      : elasticity <= 80
      ? "text-orange-400"
      : "text-red-400";

  return (
    <div className="p-3 space-y-4 text-sm">
      {/* ── Config Panel ─────────────────────────────────── */}
      <div className="bg-gray-800/60 rounded-xl border border-gray-700/50 overflow-hidden">
        <button
          onClick={() => setConfigOpen((o) => !o)}
          className="w-full flex items-center justify-between px-3.5 py-2.5 hover:bg-gray-700/30 transition-colors"
        >
          <h3 className="text-gray-300 font-semibold text-xs uppercase tracking-wider">
            ⚙️ Configuración del Feed
          </h3>
          <span className="text-gray-500 text-xs">{configOpen ? "▲" : "▼"}</span>
        </button>

        {configOpen && (
          <div className="px-3.5 pb-3.5 space-y-4 border-t border-gray-700/30 pt-3">
            {/* Elasticity */}
            <div>
              <div className="flex items-center justify-between mb-1">
                <span className="text-[11px] text-gray-400">Elasticidad</span>
                <span className={`text-[11px] font-bold ${elasticityTextColor}`}>
                  {elasticityLabel} ({elasticity}%)
                </span>
              </div>
              <ConfigSlider
                value={elasticity}
                min={0}
                max={100}
                step={5}
                onChange={onElasticityChange}
                leftLabel="Lento"
                rightLabel="Rápido"
                thumbColor={elasticityColor}
              />
              <p className="text-[9px] text-gray-600 mt-1">
                Qué tan rápido el feed se adapta a interacciones recientes.
              </p>
            </div>

            {/* Batch Size */}
            <div>
              <ConfigSlider
                label="Items por carga"
                value={batchSize}
                min={2}
                max={20}
                step={1}
                onChange={onBatchSizeChange}
                displayValue={`${batchSize} items`}
                thumbColor="#8b5cf6"
              />
              <p className="text-[9px] text-gray-600 mt-1">
                Menos items = más oportunidades de adaptarse entre cargas.
              </p>
            </div>

            {/* Signal Weights */}
            <div>
              <h4 className="text-[11px] text-gray-400 mb-2 font-semibold">
                Pesos de Señales
              </h4>
              <div className="space-y-2">
                <SignalWeightSlider
                  icon="❤️"
                  label="Like"
                  value={signalWeights.like ?? 3.0}
                  min={0}
                  max={10}
                  step={0.5}
                  onChange={(v) => updateWeight("like", v)}
                />
                <SignalWeightSlider
                  icon="📤"
                  label="Share"
                  value={signalWeights.share ?? 5.0}
                  min={0}
                  max={10}
                  step={0.5}
                  onChange={(v) => updateWeight("share", v)}
                />
                <SignalWeightSlider
                  icon="💾"
                  label="Guardar"
                  value={signalWeights.save ?? 3.0}
                  min={0}
                  max={10}
                  step={0.5}
                  onChange={(v) => updateWeight("save", v)}
                />
                <SignalWeightSlider
                  icon="⏭️"
                  label="Skip"
                  value={signalWeights.skip ?? -0.5}
                  min={-5}
                  max={0}
                  step={0.1}
                  onChange={(v) => updateWeight("skip", v)}
                />
                <SignalWeightSlider
                  icon="👁️"
                  label="Vista"
                  value={signalWeights.view ?? 0.0}
                  min={-1}
                  max={1}
                  step={0.1}
                  onChange={(v) => updateWeight("view", v)}
                />
                <SignalWeightSlider
                  icon="○"
                  label="Impresión"
                  value={signalWeights.impression ?? 0.0}
                  min={-1}
                  max={1}
                  step={0.1}
                  onChange={(v) => updateWeight("impression", v)}
                />
                <SignalWeightSlider
                  icon="⊘"
                  label="No interesa"
                  value={signalWeights.not_interested ?? -2.0}
                  min={-10}
                  max={0}
                  step={0.5}
                  onChange={(v) => updateWeight("not_interested", v)}
                />
              </div>
              <p className="text-[9px] text-gray-600 mt-1.5">
                Controla el impacto de cada tipo de interacción. Like/Share altos = cambio rápido. Impresión/Vista en 0 = no afectan.
              </p>
            </div>
          </div>
        )}
      </div>

      {/* ── Category Affinities ──────────────────────────── */}
      <div>
        <div className="flex rounded-lg bg-gray-800/60 border border-gray-700/50 p-0.5 mb-3">
          <button
            onClick={() => setShowEffective(true)}
            className={`flex-1 text-[11px] font-semibold py-1.5 px-2 rounded-md transition-all ${
              showEffective
                ? "bg-purple-600 text-white shadow-sm"
                : "text-gray-500 hover:text-gray-300"
            }`}
          >
            ✦ Lo que usa el Feed
          </button>
          <button
            onClick={() => setShowEffective(false)}
            className={`flex-1 text-[11px] font-semibold py-1.5 px-2 rounded-md transition-all ${
              !showEffective
                ? "bg-gray-600 text-white shadow-sm"
                : "text-gray-500 hover:text-gray-300"
            }`}
          >
            📊 Historial Acumulado
          </button>
        </div>

        {showEffective && data.effective_affinities ? (
          <div className="space-y-2">
            {(() => {
              const effMax = Math.max(1, ...data.effective_affinities.map((a) => Math.abs(a.score)));
              return data.effective_affinities.map((aff) => (
                <AffinityBar
                  key={aff.category}
                  category={aff.category}
                  score={aff.score}
                  color={aff.color}
                  maxScore={effMax}
                />
              ));
            })()}
            <p className="text-[9px] text-gray-600 mt-1">
              Mezcla de historial ({100 - elasticity}%) + reciente ({elasticity}%). Esto decide tu feed.
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            {data.affinities.map((aff) => (
              <AffinityBar
                key={aff.category}
                category={aff.category}
                score={aff.score}
                color={aff.color}
                maxScore={maxScore}
              />
            ))}
            <p className="text-[9px] text-gray-600 mt-1">
              Scores acumulados en Redis desde todas las interacciones históricas.
            </p>
          </div>
        )}
      </div>

      {/* ── Recent Events ────────────────────────────────── */}
      <div>
        <h3 className="text-gray-300 font-semibold mb-3 text-xs uppercase tracking-wider">
          Ultimas Interacciones
        </h3>
        <div className="space-y-1.5 max-h-48 overflow-y-auto">
          {data.recent_events.length === 0 && (
            <p className="text-gray-600">Sin interacciones recientes</p>
          )}
          {data.recent_events.map((ev, i) => (
            <div
              key={i}
              className="flex items-center gap-2 text-xs bg-gray-800/50 rounded-lg px-2.5 py-1.5"
            >
              <EventIcon type={ev.event_type} />
              <span className="text-gray-400 truncate flex-1">
                {ev.event_type}
              </span>
              <span className="text-gray-600">{ev.category}</span>
            </div>
          ))}
        </div>
      </div>

      {/* ── Session Stats ────────────────────────────────── */}
      <div>
        <h3 className="text-gray-300 font-semibold mb-3 text-xs uppercase tracking-wider">
          Stats de Sesion
        </h3>
        <div className="grid grid-cols-3 gap-2">
          <StatBox label="Vistos" value={data.session_stats.items_seen} />
          <StatBox label="Likes" value={data.session_stats.likes_given} />
          <StatBox label="Skips" value={data.session_stats.skips} />
        </div>
      </div>
    </div>
  );
}

/* ─── Small components ─────────────────────────────────────── */
function EventIcon({ type }) {
  const colors = {
    like: "text-red-400",
    share: "text-blue-400",
    save: "text-yellow-400",
    skip: "text-gray-500",
    view: "text-green-400",
    impression: "text-gray-600",
    not_interested: "text-red-600",
  };

  return (
    <span className={`text-base ${colors[type] || "text-gray-500"}`}>
      {type === "like" && "♥"}
      {type === "share" && "↗"}
      {type === "save" && "★"}
      {type === "skip" && "»"}
      {type === "view" && "●"}
      {type === "impression" && "○"}
      {type === "not_interested" && "⊘"}
    </span>
  );
}

function StatBox({ label, value }) {
  return (
    <div className="bg-gray-800/50 rounded-lg p-2.5 text-center">
      <div className="text-lg font-bold text-white">{value}</div>
      <div className="text-gray-500 text-xs">{label}</div>
    </div>
  );
}
