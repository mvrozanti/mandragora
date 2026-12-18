#!/usr/bin/env node
// Bake a settled force layout into graph.json (x/y per node) so the browser
// viewer renders instantly instead of running the cold-start simulation.
// Uses the same d3-force as the browser (vendored under ./node_modules).
const fs = require("fs");
const d3 = require("d3-force");

const graphPath = process.argv[2];
if (!graphPath) {
  console.error("usage: node layout.js graph.json");
  process.exit(2);
}

const g = JSON.parse(fs.readFileSync(graphPath, "utf8"));
for (const n of g.nodes) n.r = 2.2 + Math.sqrt(n.deg || 0) * 1.6;

// forceLink mutates its link objects in place (id strings -> node refs); copy
// them so the graph's own `links` stay serialisable id strings.
const links = g.links.map((l) => ({ source: l.source, target: l.target }));

const sim = d3
  .forceSimulation(g.nodes)
  .force("link", d3.forceLink(links).id((d) => d.id).distance(36).strength(0.45))
  .force("charge", d3.forceManyBody().strength(-46).distanceMax(420))
  .force("center", d3.forceCenter(0, 0).strength(0.04))
  .force("collide", d3.forceCollide().radius((d) => d.r + 1.5).strength(0.9))
  .force("x", d3.forceX(0).strength(0.02))
  .force("y", d3.forceY(0).strength(0.02))
  .alpha(1)
  .alphaDecay(0.01)
  .velocityDecay(0.32)
  .stop();

let ticks = 0;
while (sim.alpha() > sim.alphaMin()) {
  sim.tick();
  ticks++;
}

for (const n of g.nodes) {
  n.x = Math.round(n.x * 10) / 10;
  n.y = Math.round(n.y * 10) / 10;
  delete n.r;
  delete n.vx;
  delete n.vy;
  delete n.index;
}

fs.writeFileSync(graphPath, JSON.stringify(g));
console.error(`layout.js: baked x/y for ${g.nodes.length} nodes in ${ticks} ticks`);
