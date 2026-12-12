import * as d3 from "d3";
import { useEffect, useRef } from "react";
import {
  communityColour,
  edgeKey,
  edgeWidth,
  nodeRadius,
  sentimentColour,
} from "../lib/state";
import type { Character, Graph, GraphEdge } from "../lib/types";

export interface EdgeHover {
  edge: GraphEdge;
  x: number;
  y: number;
}

interface Props {
  graph: Graph;
  edges: GraphEdge[]; // edges to draw (subset of graph.edges)
  baseline: number; // book median sentiment
  characters: Map<string, Character>;
  selected: string | null;
  highlighted: Set<string>;
  onSelect: (id: string | null) => void;
  onEdgeHover: (hover: EdgeHover | null) => void;
}

interface SimNode extends d3.SimulationNodeDatum {
  id: string;
  r: number;
  colour: string;
  rank: number;
}

interface SimLink extends d3.SimulationLinkDatum<SimNode> {
  key: string;
  edge: GraphEdge;
  width: number;
  colour: string;
}

const REDUCED =
  typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
const DURATION = REDUCED ? 0 : 650;
const LABEL_RANK = 10;

export function ForceGraph({ graph, edges, baseline, characters, selected, highlighted, onSelect, onEdgeHover }: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const sim = useRef<d3.Simulation<SimNode, SimLink> | null>(null);
  const positions = useRef(new Map<string, { x: number; y: number }>());
  const size = useRef({ w: 800, h: 600 });
  const fitted = useRef(false);
  const handlers = useRef({ onSelect, onEdgeHover });
  handlers.current = { onSelect, onEdgeHover };

  // One-time setup: layers, zoom, resize observer, simulation.
  useEffect(() => {
    const svg = d3.select(svgRef.current!);
    const root = svg.append("g").attr("class", "viewport");
    root.append("g").attr("class", "links");
    root.append("g").attr("class", "nodes");
    root.append("g").attr("class", "labels");

    let userZoomed = false;
    const zoom = d3
      .zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.25, 4])
      .on("zoom", (ev) => {
        if (ev.sourceEvent) userZoomed = true; // a person dragged or scrolled
        root.attr("transform", ev.transform.toString());
      });
    svg.call(zoom).on("dblclick.zoom", null);

    // Fit the whole network in view once the layout settles, unless the reader has zoomed.
    const fit = () => {
      const ns = sim.current?.nodes() ?? [];
      if (userZoomed || ns.length === 0) return;
      const pad = 40;
      const x0 = d3.min(ns, (n) => n.x! - n.r)! - pad;
      const x1 = d3.max(ns, (n) => n.x! + n.r)! + pad;
      const y0 = d3.min(ns, (n) => n.y! - n.r)! - pad;
      const y1 = d3.max(ns, (n) => n.y! + n.r + 16)! + pad;
      const { w, h } = size.current;
      const k = Math.min(1.4, w / (x1 - x0), h / (y1 - y0));
      const tr = d3.zoomIdentity.translate(w / 2 - (k * (x0 + x1)) / 2, h / 2 - (k * (y0 + y1)) / 2).scale(k);
      svg.transition().duration(DURATION).call(zoom.transform, tr);
    };
    svg.on("click", (ev) => {
      if (ev.target === svgRef.current) handlers.current.onSelect(null);
    });

    const resize = () => {
      const rect = svgRef.current!.getBoundingClientRect();
      size.current = { w: Math.max(rect.width, 200), h: Math.max(rect.height, 200) };
      svg.attr("viewBox", `0 0 ${size.current.w} ${size.current.h}`);
      sim.current
        ?.force("x", d3.forceX<SimNode>(size.current.w / 2).strength(0.045))
        .force("y", d3.forceY<SimNode>(size.current.h / 2).strength(0.065))
        .alpha(0.3)
        .restart();
    };
    const ro = new ResizeObserver(resize);
    ro.observe(svgRef.current!);

    sim.current = d3
      .forceSimulation<SimNode, SimLink>()
      .force("charge", d3.forceManyBody<SimNode>().strength((d) => -260 - d.r * 16).distanceMax(600))
      .force("collide", d3.forceCollide<SimNode>((d) => d.r + 14))
      .force("x", d3.forceX<SimNode>(size.current.w / 2).strength(0.045))
      .force("y", d3.forceY<SimNode>(size.current.h / 2).strength(0.065))
      .alphaDecay(0.035)
      .on("end", fit)
      .on("tick", () => {
        if (!fitted.current && sim.current!.alpha() < 0.08) {
          fitted.current = true;
          fit();
        }
        root
          .select<SVGGElement>("g.links")
          .selectAll<SVGLineElement, SimLink>("line")
          .attr("x1", (d) => (d.source as SimNode).x!)
          .attr("y1", (d) => (d.source as SimNode).y!)
          .attr("x2", (d) => (d.target as SimNode).x!)
          .attr("y2", (d) => (d.target as SimNode).y!);
        root
          .select<SVGGElement>("g.nodes")
          .selectAll<SVGGElement, SimNode>("g.node")
          .attr("transform", (d) => `translate(${d.x},${d.y})`);
        root
          .select<SVGGElement>("g.labels")
          .selectAll<SVGTextElement, SimNode>("text")
          .attr("x", (d) => d.x!)
          .attr("y", (d) => d.y! + d.r + 13);
        for (const n of sim.current!.nodes()) positions.current.set(n.id, { x: n.x!, y: n.y! });
      });
    resize();

    return () => {
      ro.disconnect();
      sim.current?.stop();
      sim.current = null;
      svg.selectAll("*").remove();
      svg.on(".zoom", null).on("click", null);
    };
  }, []);

  // Data join whenever the graph (chapter / mode) changes.
  useEffect(() => {
    const s = sim.current;
    if (!s || !svgRef.current) return;
    const svg = d3.select(svgRef.current);
    const { w, h } = size.current;
    const maxEigen = d3.max(graph.nodes, (n) => n.eigenvector) ?? 1;
    const maxWeight = d3.max(edges, (e) => e.weight) ?? 1;

    const neighbours = new Map<string, string[]>();
    for (const e of edges) {
      neighbours.set(e.source, [...(neighbours.get(e.source) ?? []), e.target]);
      neighbours.set(e.target, [...(neighbours.get(e.target) ?? []), e.source]);
    }
    const nodes: SimNode[] = graph.nodes.map((n) => {
      let p = positions.current.get(n.id);
      if (!p) {
        const anchor = (neighbours.get(n.id) ?? []).map((id) => positions.current.get(id)).find(Boolean);
        const base = anchor ?? { x: w / 2, y: h / 2 };
        p = { x: base.x + (Math.random() - 0.5) * 60, y: base.y + (Math.random() - 0.5) * 60 };
      }
      return {
        id: n.id,
        x: p.x,
        y: p.y,
        r: nodeRadius(n.eigenvector, maxEigen),
        colour: communityColour(n.community),
        rank: n.rank,
      };
    });
    const byId = new Map(nodes.map((n) => [n.id, n]));
    const links: SimLink[] = edges
      .filter((e) => byId.has(e.source) && byId.has(e.target))
      .map((e) => ({
        key: edgeKey(e.source, e.target),
        source: byId.get(e.source)!,
        target: byId.get(e.target)!,
        edge: e,
        width: edgeWidth(e.weight, maxWeight),
        colour: sentimentColour(e.sentiment, baseline),
      }));

    const t = svg.transition().duration(DURATION).ease(d3.easeCubicInOut);

    const link = svg
      .select<SVGGElement>("g.links")
      .selectAll<SVGLineElement, SimLink>("line")
      .data(links, (d) => d.key);
    link.exit().transition(t as never).attr("stroke-opacity", 0).remove();
    const linkEnter = link
      .enter()
      .append("line")
      .attr("class", "link")
      .attr("stroke-opacity", 0)
      .attr("stroke-width", (d) => d.width)
      .attr("stroke", (d) => d.colour)
      .on("mousemove", (ev: MouseEvent, d) => handlers.current.onEdgeHover({ edge: d.edge, x: ev.clientX, y: ev.clientY }))
      .on("mouseleave", () => handlers.current.onEdgeHover(null));
    linkEnter
      .merge(link)
      .transition(t as never)
      .attr("stroke-opacity", 0.72)
      .attr("stroke-width", (d) => d.width)
      .attr("stroke", (d) => d.colour);

    const node = svg
      .select<SVGGElement>("g.nodes")
      .selectAll<SVGGElement, SimNode>("g.node")
      .data(nodes, (d) => d.id);
    node.exit().select("circle").transition(t as never).attr("r", 0);
    node.exit().transition(t as never).remove();
    const nodeEnter = node
      .enter()
      .append("g")
      .attr("class", "node")
      .attr("transform", (d) => `translate(${d.x},${d.y})`)
      .on("click", (ev: MouseEvent, d) => {
        ev.stopPropagation();
        handlers.current.onSelect(d.id);
      })
      .call(
        d3
          .drag<SVGGElement, SimNode>()
          .on("start", (ev, d) => {
            if (!ev.active) s.alphaTarget(0.25).restart();
            d.fx = d.x;
            d.fy = d.y;
          })
          .on("drag", (ev, d) => {
            d.fx = ev.x;
            d.fy = ev.y;
          })
          .on("end", (ev, d) => {
            if (!ev.active) s.alphaTarget(0);
            d.fx = null;
            d.fy = null;
          }),
      );
    nodeEnter.append("circle").attr("r", 0).attr("fill", (d) => d.colour);
    nodeEnter.append("title");
    const nodeAll = nodeEnter.merge(node);
    nodeAll.select("title").text((d) => characters.get(d.id)?.name ?? d.id);
    nodeAll
      .select<SVGCircleElement>("circle")
      .transition(t as never)
      .attr("r", (d) => d.r)
      .attr("fill", (d) => d.colour);

    const label = svg
      .select<SVGGElement>("g.labels")
      .selectAll<SVGTextElement, SimNode>("text")
      .data(nodes, (d) => d.id);
    label.exit().remove();
    label
      .enter()
      .append("text")
      .attr("class", "label")
      .attr("text-anchor", "middle")
      .attr("x", (d) => d.x!)
      .attr("y", (d) => d.y! + d.r + 13)
      .merge(label)
      .text((d) => characters.get(d.id)?.name ?? d.id)
      .classed("minor", (d) => d.rank > LABEL_RANK);

    s.nodes(nodes);
    s.force(
      "link",
      d3
        .forceLink<SimNode, SimLink>(links)
        .id((d) => d.id)
        .distance((d) => 90 + 90 / Math.sqrt(1 + d.edge.weight) + ((d.source as SimNode).r + (d.target as SimNode).r))
        .strength((d) => Math.min(0.6, 0.04 + d.width / 30)),
    );
    fitted.current = false;
    s.alpha(0.55).restart();
  }, [graph, edges, baseline, characters]);

  // Selection / search highlighting.
  useEffect(() => {
    if (!svgRef.current) return;
    const svg = d3.select(svgRef.current);
    const focus = new Set<string>();
    if (selected) {
      focus.add(selected);
      for (const e of graph.edges) {
        if (e.source === selected) focus.add(e.target);
        if (e.target === selected) focus.add(e.source);
      }
    }
    const active = selected !== null || highlighted.size > 0;
    const lit = (id: string) => !active || focus.has(id) || highlighted.has(id);
    svg
      .selectAll<SVGGElement, SimNode>("g.node")
      .classed("dim", (d) => !lit(d.id))
      .classed("selected", (d) => d.id === selected)
      .classed("hit", (d) => highlighted.has(d.id));
    svg
      .selectAll<SVGTextElement, SimNode>("text.label")
      .classed("dim", (d) => !lit(d.id))
      .classed("force", (d) => d.id === selected || highlighted.has(d.id) || (selected !== null && focus.has(d.id)));
    svg.selectAll<SVGLineElement, SimLink>("line.link").classed("dim", (d) => {
      if (selected) return d.edge.source !== selected && d.edge.target !== selected;
      if (highlighted.size) return !highlighted.has(d.edge.source) && !highlighted.has(d.edge.target);
      return false;
    });
  }, [selected, highlighted, graph]);

  return <svg ref={svgRef} className="force-graph" role="img" aria-label="Character network" />;
}
