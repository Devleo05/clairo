"use client";

import { useId, useState } from "react";
import { buildSankeyData, type CostCalculation, type SankeyFlowKey } from "./costFlow";
import { formatINR } from "./caseDashboard";

function formatShare(share: number, determined: boolean): string {
  if (!determined) return "—";
  const pct = Math.round(share * 1000) / 10;
  return `${pct % 1 === 0 ? pct.toFixed(0) : pct.toFixed(1)}%`;
}

export default function SankeyCostFlow({
  title,
  calculation,
  workflowStatus,
}: {
  title: string;
  calculation: CostCalculation;
  workflowStatus?: string;
}) {
  const [activeKey, setActiveKey] = useState<SankeyFlowKey | null>(null);
  const titleId = useId();
  const descId = useId();
  const sankey = buildSankeyData(calculation, workflowStatus);

  const summaryParts = sankey.links.map(
    (link) =>
      `${link.label}: ${formatINR(link.amountPaise)} (${formatShare(link.share, sankey.determined)})`,
  );
  const descText = `${sankey.source.label} ${formatINR(sankey.source.amountPaise)} flows to ${summaryParts.join("; ")}.`;

  const activeLink = activeKey ? sankey.links.find((link) => link.key === activeKey) : null;

  return (
    <figure className="sankey-figure" aria-label={`${title} Sankey diagram`}>
      <div className="sankey-header">
        <span className="sankey-source-summary">
          <span className="meta-label">{sankey.source.label}</span>{" "}
          <strong className={sankey.source.amountPaise === null ? "unknown-value" : "money"}>
            {formatINR(sankey.source.amountPaise)}
          </strong>
        </span>
        <span className="sankey-active-readout muted" aria-live="polite">
          {activeLink
            ? `${activeLink.label}: ${formatINR(activeLink.amountPaise)} (${formatShare(activeLink.share, sankey.determined)})`
            : sankey.determined
              ? "Focus or hover a flow ribbon to inspect share"
              : "Pending verification — flows undetermined"}
        </span>
      </div>

      <svg
        className="sankey-svg"
        viewBox={`0 0 ${sankey.width} ${sankey.height}`}
        role="img"
        aria-labelledby={titleId}
        aria-describedby={descId}
      >
        <title id={titleId}>{title} proportional cost flow</title>
        <desc id={descId}>{descText}</desc>

        {/* Source bar (Billed Total) */}
        <rect
          className="sankey-node sankey-node-billed"
          x={sankey.source.x}
          y={sankey.source.y}
          width={sankey.source.width}
          height={sankey.source.height}
          rx={2}
        />

        {/* Flow ribbons and target nodes */}
        {sankey.links.map((link, index) => {
          const target = sankey.targets[index];
          const isActive = activeKey === link.key;
          const isDimmed = activeKey !== null && activeKey !== link.key;
          const midY = target.y + target.height / 2;
          const labelX = target.x + target.width + 10;
          const isZeroFlow = sankey.determined && link.share === 0;

          return (
            <g
              key={link.key}
              className={`sankey-flow sankey-flow-${link.key}`}
              data-active={isActive ? "true" : "false"}
              data-dimmed={isDimmed ? "true" : "false"}
              data-determined={sankey.determined ? "true" : "false"}
              data-zero={isZeroFlow ? "true" : "false"}
              tabIndex={0}
              role="graphics-symbol"
              aria-label={`${link.label}: ${formatINR(link.amountPaise)} (${formatShare(link.share, sankey.determined)})`}
              onMouseEnter={() => setActiveKey(link.key)}
              onMouseLeave={() => setActiveKey(null)}
              onFocus={() => setActiveKey(link.key)}
              onBlur={() => setActiveKey(null)}
            >
              <path className="sankey-ribbon" d={link.path} />
              <rect
                className={`sankey-node sankey-node-${link.key}`}
                x={target.x}
                y={target.y}
                width={target.width}
                height={target.height}
                rx={2}
              />
              <text className="sankey-label" x={labelX} y={midY - 3}>
                {target.label}
              </text>
              <text className="sankey-value" x={labelX} y={midY + 12}>
                {formatINR(target.amountPaise)}
                {sankey.determined ? ` · ${formatShare(link.share, sankey.determined)}` : ""}
              </text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}
