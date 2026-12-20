<script setup lang="ts">
import { computed } from "vue";
import type { FormalModel } from "../types/pipeline";

const props = defineProps<{
  formalModel: FormalModel;
}>();

interface PositionedNode {
  id: string;
  label: string;
  stereotype: string;
  subtitle?: string;
  x: number;
  y: number;
  w: number;
  h: number;
  kind: "sujeto" | "objeto" | "estado";
}

const NODE_W = 156;
const NODE_H = 54;
const GAP_X = 48;
const MARGIN_X = 36;

const layout = computed(() => {
  const concepts = props.formalModel.concepts || [];
  const conditions = props.formalModel.conditions || [];

  const conceptNodes: PositionedNode[] = concepts.map((c, idx) => ({
    id: c.lemma,
    label: c.display_name,
    stereotype: `<<${c.category}>>`,
    x: MARGIN_X + idx * (NODE_W + GAP_X),
    y: 44,
    w: NODE_W,
    h: NODE_H,
    kind: c.category === "Sujeto" ? "sujeto" : "objeto",
  }));

  const stateNodes: PositionedNode[] = conditions.map((st, idx) => ({
    id: `state:${st.state}`,
    label: st.display_name,
    stereotype: "<<Estado>>",
    subtitle: st.predicate_id,
    x: MARGIN_X + idx * (NODE_W + GAP_X),
    y: 210,
    w: NODE_W,
    h: NODE_H,
    kind: "estado",
  }));

  const conceptByLemma = new Map<string, PositionedNode>();
  for (const n of conceptNodes) {
    conceptByLemma.set(n.id, n);
  }
  const stateByLemma = new Map<string, PositionedNode>();
  for (const st of conditions) {
    const found = stateNodes.find((n) => n.id === `state:${st.state}`);
    if (found) stateByLemma.set(st.state, found);
  }

  // Mapear restricciones por (origin, relation, target)
  const restrictions = new Map<string, string[]>();
  for (const rt of props.formalModel.restricted_tuples || []) {
    const key = `${rt.origin}|${rt.relation}|${rt.target}`;
    const list = restrictions.get(key) || [];
    if (!list.includes(rt.condition_state)) list.push(rt.condition_state);
    restrictions.set(key, list);
  }

  const relationEdges: Array<{
    key: string;
    path: string;
    labelX: number;
    labelY: number;
    label: string;
    restricted: boolean;
  }> = [];

  (props.formalModel.relations || []).forEach((rel, idx) => {
    const orig = conceptByLemma.get(rel.origin);
    const targ = conceptByLemma.get(rel.target);
    if (!orig || !targ) return;

    const x1 = orig.x + orig.w / 2;
    const y1 = orig.y + orig.h;
    const x2 = targ.x + targ.w / 2;
    const y2 = targ.y + targ.h;
    const arcLift = 42 + (idx % 3) * 24;
    const ctrlX = (x1 + x2) / 2;
    const ctrlY = Math.max(y1, y2) + arcLift;

    const states = restrictions.get(`${rel.origin}|${rel.relation}|${rel.target}`) || [];
    const label = states.length ? `${rel.relation} [${states.join(", ")}]` : rel.relation;

    relationEdges.push({
      key: `${rel.origin}-${rel.relation}-${rel.target}-${idx}`,
      path: `M ${x1} ${y1} Q ${ctrlX} ${ctrlY} ${x2} ${y2}`,
      labelX: ctrlX,
      labelY: (y1 + 2 * ctrlY + y2) / 4 - 4,
      label,
      restricted: states.length > 0,
    });
  });

  const stateEdges: Array<{
    key: string;
    x1: number;
    y1: number;
    x2: number;
    y2: number;
    label: string;
  }> = [];

  (props.formalModel.restricted_tuples || []).forEach((rt, idx) => {
    const stNode = stateByLemma.get(rt.condition_state);
    const targNode = conceptByLemma.get(rt.target);
    if (!stNode || !targNode) return;
    stateEdges.push({
      key: `st-${rt.condition_state}-${rt.target}-${idx}`,
      x1: stNode.x + stNode.w / 2,
      y1: stNode.y,
      x2: targNode.x + targNode.w / 2,
      y2: targNode.y + targNode.h,
      label: `restricts ${rt.relation}`,
    });
  });

  const maxCols = Math.max(conceptNodes.length, stateNodes.length, 2);
  const width = Math.max(420, MARGIN_X * 2 + maxCols * NODE_W + (maxCols - 1) * GAP_X);
  const height = stateNodes.length > 0 ? 300 : 210;

  return {
    width,
    height,
    conceptNodes,
    stateNodes,
    relationEdges,
    stateEdges,
  };
});

function nodeColors(kind: PositionedNode["kind"]) {
  if (kind === "sujeto") {
    return { fill: "#1e1b4b", stroke: "#6366f1", stereo: "#a5b4fc" };
  }
  if (kind === "objeto") {
    return { fill: "#083344", stroke: "#06b6d4", stereo: "#67e8f9" };
  }
  return { fill: "#451a03", stroke: "#f59e0b", stereo: "#fcd34d" };
}
</script>

<template>
  <div class="rounded-md border border-slate-800 bg-slate-950 p-2 overflow-x-auto">
    <svg
      data-testid="formal-diagram-svg"
      :viewBox="`0 0 ${layout.width} ${layout.height}`"
      class="w-full min-w-[360px] h-auto"
      role="img"
      aria-label="Diagrama visual del modelo formal LEL"
    >
      <defs>
        <marker
          id="arrow-rel"
          viewBox="0 0 10 10"
          refX="9"
          refY="5"
          markerWidth="6"
          markerHeight="6"
          orient="auto-start-reverse"
        >
          <path d="M 0 0 L 10 5 L 0 10 z" fill="#38bdf8" />
        </marker>
        <marker
          id="arrow-restricted"
          viewBox="0 0 10 10"
          refX="9"
          refY="5"
          markerWidth="6"
          markerHeight="6"
          orient="auto-start-reverse"
        >
          <path d="M 0 0 L 10 5 L 0 10 z" fill="#34d399" />
        </marker>
        <marker
          id="arrow-state"
          viewBox="0 0 10 10"
          refX="9"
          refY="5"
          markerWidth="6"
          markerHeight="6"
          orient="auto-start-reverse"
        >
          <path d="M 0 0 L 10 5 L 0 10 z" fill="#f59e0b" />
        </marker>
      </defs>

      <!-- Aristas de restricción desde Estados -->
      <g v-for="edge in layout.stateEdges" :key="edge.key">
        <line
          :x1="edge.x1"
          :y1="edge.y1"
          :x2="edge.x2"
          :y2="edge.y2"
          stroke="#f59e0b"
          stroke-width="1.3"
          stroke-dasharray="4 3"
          marker-end="url(#arrow-state)"
        />
        <text
          :x="(edge.x1 + edge.x2) / 2"
          :y="(edge.y1 + edge.y2) / 2"
          text-anchor="middle"
          fill="#fcd34d"
          font-size="10"
          font-family="monospace"
        >
          {{ edge.label }}
        </text>
      </g>

      <!-- Aristas de relaciones dirigidas -->
      <g v-for="edge in layout.relationEdges" :key="edge.key">
        <path
          :d="edge.path"
          fill="none"
          :stroke="edge.restricted ? '#34d399' : '#38bdf8'"
          stroke-width="1.8"
          :marker-end="edge.restricted ? 'url(#arrow-restricted)' : 'url(#arrow-rel)'"
        />
        <text
          :x="edge.labelX"
          :y="edge.labelY"
          text-anchor="middle"
          :fill="edge.restricted ? '#6ee7b7' : '#bae6fd'"
          font-size="11"
          font-weight="600"
          font-family="monospace"
        >
          {{ edge.label }}
        </text>
      </g>

      <!-- Nodos de Conceptos (Sujeto / Objeto) -->
      <g v-for="node in layout.conceptNodes" :key="node.id">
        <rect
          :x="node.x"
          :y="node.y"
          :width="node.w"
          :height="node.h"
          rx="8"
          :fill="nodeColors(node.kind).fill"
          :stroke="nodeColors(node.kind).stroke"
          stroke-width="1.6"
        />
        <text
          :x="node.x + node.w / 2"
          :y="node.y + 20"
          text-anchor="middle"
          :fill="nodeColors(node.kind).stereo"
          font-size="10"
          font-family="monospace"
        >
          {{ node.stereotype }}
        </text>
        <text
          :x="node.x + node.w / 2"
          :y="node.y + 39"
          text-anchor="middle"
          fill="#f8fafc"
          font-size="13"
          font-weight="700"
          font-family="sans-serif"
        >
          {{ node.label }}
        </text>
      </g>

      <!-- Nodos de Estados -->
      <g v-for="node in layout.stateNodes" :key="node.id">
        <rect
          :x="node.x"
          :y="node.y"
          :width="node.w"
          :height="node.h"
          rx="8"
          :fill="nodeColors(node.kind).fill"
          :stroke="nodeColors(node.kind).stroke"
          stroke-width="1.6"
        />
        <text
          :x="node.x + node.w / 2"
          :y="node.y + 18"
          text-anchor="middle"
          :fill="nodeColors(node.kind).stereo"
          font-size="10"
          font-family="monospace"
        >
          {{ node.stereotype }}
        </text>
        <text
          :x="node.x + node.w / 2"
          :y="node.y + 37"
          text-anchor="middle"
          fill="#fef3c7"
          font-size="12"
          font-weight="700"
          font-family="sans-serif"
        >
          {{ node.label }}
        </text>
      </g>
    </svg>
  </div>
</template>
