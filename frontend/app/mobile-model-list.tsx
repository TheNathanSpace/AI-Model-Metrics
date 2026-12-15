"use client";

import { CombinedModel } from "@/app/client";
import {
    INPUT_MODALITY_OPTIONS,
    OUTPUT_MODALITY_OPTIONS,
} from "@/app/filters/modality-options";
import { InputModalityIcons, OutputModalityIcons } from "@/app/modality-icons";
import { MuiFontSans } from "@/app/mui-font";
import { formatTokenMillions, usageCost } from "@/app/usage-cost";
import {
    creatorLabel,
    formatContextLength,
    formatExactPrice,
    formatLatencyMilliseconds,
    formatLatencySeconds,
    formatNumber,
    formatParameterCount,
    formatParametersB,
    formatPrice,
    formatReadableNumber,
    formatThroughput,
    formatTimestamp,
    toTitleCase,
} from "@/app/utility";
import ChevronLeftIcon from "@mui/icons-material/ChevronLeft";
import ChevronRightIcon from "@mui/icons-material/ChevronRight";
import ExpandLessIcon from "@mui/icons-material/ExpandLess";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import PushPinIcon from "@mui/icons-material/PushPin";
import PushPinOutlinedIcon from "@mui/icons-material/PushPinOutlined";
import {
    Button,
    ClickAwayListener,
    IconButton,
    Link,
    Tooltip,
} from "@mui/material";
import { type ReactNode, useRef, useState } from "react";

const MOBILE_PAGE_SIZE = 25;
const DASH = "—";

export type RankedModel = CombinedModel & { rank?: number };

function formatBenchmarkText(value: number | null | undefined): string {
    if (typeof value !== "number") {
        return DASH;
    }
    const formatted = formatNumber(value);
    return formatted === undefined ? DASH : String(formatted);
}

function renderBenchmarkMetric(
    value: number | null | undefined,
    url: string | null | undefined,
): ReactNode {
    const text = formatBenchmarkText(value);
    if (text === DASH || typeof url !== "string" || url === "") {
        return text;
    }
    return (
        <Link href={url} target="_blank" rel="noopener noreferrer">
            {text}
        </Link>
    );
}

function modalityText(
    modalities: readonly string[] | undefined,
    order: readonly string[],
): string {
    if (!modalities || modalities.length === 0) {
        return DASH;
    }
    const present = new Set(modalities);
    const ordered = order.filter((item) => present.has(item));
    if (ordered.length === 0) {
        return DASH;
    }
    return ordered.map((item) => toTitleCase(item)).join(", ");
}

function formatOpenWeights(value: boolean | null | undefined): string {
    if (typeof value !== "boolean") {
        return DASH;
    }
    return value ? "Yes" : "No";
}

function formatCodingBreakdown(model: CombinedModel): string | undefined {
    const frontier = model.benchmark_coding_frontier;
    const terminal = model.benchmark_coding_terminal;
    if (typeof frontier !== "number" || typeof terminal !== "number") {
        return undefined;
    }
    return `${formatBenchmarkText(frontier)} / ${formatBenchmarkText(terminal)}`;
}

type MetricSlot = {
    label: string;
    value: ReactNode;
    highlighted: boolean;
};

function secondaryMetricSlot(
    model: CombinedModel,
    activeSortField: string | undefined,
): MetricSlot {
    switch (activeSortField) {
        case "latency_ms": {
            return {
                label: "Latency",
                value: formatLatencySeconds(model.latency_ms) || DASH,
                highlighted: true,
            };
        }
        case "is_open_weights": {
            return {
                label: "Open Weights",
                value: formatOpenWeights(model.is_open_weights),
                highlighted: true,
            };
        }
        case "created": {
            return {
                label: "Created",
                value: formatTimestamp(model.created ?? undefined) ?? DASH,
                highlighted: true,
            };
        }
        case "knowledge_cutoff": {
            return {
                label: "Cutoff",
                value:
                    formatTimestamp(model.knowledge_cutoff ?? undefined) ??
                    DASH,
                highlighted: true,
            };
        }
        case "creator": {
            return {
                label: "Creator",
                value: creatorLabel(model.creator, model.name) || DASH,
                highlighted: true,
            };
        }
        case "pricing_input": {
            return {
                label: "Input $/1M",
                value: formatPrice(model.pricing_input) || DASH,
                highlighted: true,
            };
        }
        case "pricing_output": {
            return {
                label: "Output $/1M",
                value: formatPrice(model.pricing_output) || DASH,
                highlighted: true,
            };
        }
        default: {
            return {
                label: "Size",
                value: formatParametersB(model.parameters_b) || DASH,
                highlighted: activeSortField === "parameters_b",
            };
        }
    }
}

function MetricCell({ label, value, highlighted }: Readonly<MetricSlot>) {
    return (
        <div style={{ minWidth: 0 }}>
            <div
                style={{
                    fontSize: "0.72rem",
                    lineHeight: 1.2,
                    color: highlighted ? "#6547e6" : "rgba(0, 0, 0, 0.58)",
                    fontWeight: highlighted ? 700 : 400,
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                }}
            >
                {label}
            </div>
            <div
                style={{
                    fontSize: "0.92rem",
                    lineHeight: 1.3,
                    fontVariantNumeric: "tabular-nums",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                }}
            >
                {value}
            </div>
        </div>
    );
}

function DetailRow({
    label,
    value,
    fullWidth = false,
}: Readonly<{
    label: string;
    value: ReactNode;
    fullWidth?: boolean;
}>) {
    return (
        <div
            style={{
                minWidth: 0,
                gridColumn: fullWidth ? "1 / -1" : undefined,
            }}
        >
            <div
                style={{
                    fontSize: "0.72rem",
                    lineHeight: 1.2,
                    color: "rgba(0, 0, 0, 0.58)",
                }}
            >
                {label}
            </div>
            <div
                style={{
                    fontSize: "0.88rem",
                    lineHeight: 1.35,
                    fontVariantNumeric: "tabular-nums",
                    overflowWrap: "anywhere",
                }}
            >
                {value}
            </div>
        </div>
    );
}

/** Clearly open padlock icon (Lucide line-art style with wide shackle gap). */
function OpenWeightsIcon() {
    return (
        <svg
            width={18}
            height={18}
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden={true}
        >
            <rect width="18" height="11" x="3" y="11" rx="2" ry="2" />
            <path d="M17 11V7a5 5 0 0 0-9.33-2.5" />
        </svg>
    );
}

function OpenWeightsBadge() {
    const [open, setOpen] = useState(false);

    return (
        <ClickAwayListener
            onClickAway={() => {
                setOpen(false);
            }}
        >
            <Tooltip
                open={open}
                onOpen={() => {
                    setOpen(true);
                }}
                onClose={() => {
                    setOpen(false);
                }}
                title="Open weights"
                disableTouchListener
            >
                <IconButton
                    size="small"
                    aria-label="Open weights"
                    onClick={() => {
                        setOpen((previous) => !previous);
                    }}
                    sx={{
                        flex: "0 0 auto",
                        width: 32,
                        height: 40,
                        color: "#2E8B57",
                    }}
                >
                    <OpenWeightsIcon />
                </IconButton>
            </Tooltip>
        </ClickAwayListener>
    );
}

function ModelCard({
    model,
    pinned,
    onTogglePin,
    tokenMillions,
    activeSortField,
}: Readonly<{
    model: RankedModel;
    pinned: boolean;
    onTogglePin: (id: string) => void;
    tokenMillions: number | undefined;
    activeSortField: string | undefined;
}>) {
    const [expanded, setExpanded] = useState(false);

    const modelUsageCost =
        tokenMillions === undefined
            ? undefined
            : usageCost(
                  tokenMillions,
                  model.pricing_input,
                  model.pricing_output,
              );
    const inputPrice = formatPrice(model.pricing_input);
    const outputPrice = formatPrice(model.pricing_output);
    const priceDisplay =
        inputPrice || outputPrice
            ? `${inputPrice || DASH} / ${outputPrice || DASH}`
            : DASH;

    const costSlot: MetricSlot =
        tokenMillions === undefined
            ? {
                  label: "In / Out $/1M",
                  value: priceDisplay,
                  highlighted:
                      activeSortField === "pricing_input" ||
                      activeSortField === "pricing_output",
              }
            : {
                  label: `Cost (${formatTokenMillions(tokenMillions)}M)`,
                  value: formatPrice(modelUsageCost) || DASH,
                  highlighted: activeSortField === "usage_cost",
              };

    const primarySlots: MetricSlot[] = [
        {
            label: "Intelligence",
            value: renderBenchmarkMetric(
                model.benchmark_or_intelligence_index,
                model.url_artificial_analysis,
            ),
            highlighted: activeSortField === "benchmark_or_intelligence_index",
        },
        {
            label: "Coding",
            value: renderBenchmarkMetric(
                model.benchmark_coding,
                model.url_artificial_analysis,
            ),
            highlighted: activeSortField === "benchmark_coding",
        },
        {
            label: "Progress",
            value: renderBenchmarkMetric(
                model.benchmark_progress,
                model.url_artificial_analysis,
            ),
            highlighted: activeSortField === "benchmark_progress",
        },
        costSlot,
        {
            label: "Context",
            value: formatContextLength(model.context_length) || DASH,
            highlighted: activeSortField === "context_length",
        },
        {
            label: "Throughput",
            value: formatThroughput(model.throughput) || DASH,
            highlighted: activeSortField === "throughput",
        },
        secondaryMetricSlot(model, activeSortField),
    ];

    const breakdown = formatCodingBreakdown(model);
    const sizeCompact = formatParametersB(model.parameters_b);
    const sizeExact = formatParameterCount(model.parameters_b);
    const contextCompact = formatContextLength(model.context_length);
    const contextExact = formatReadableNumber(model.context_length);
    const latencySec = formatLatencySeconds(model.latency_ms);
    const latencyMs = formatLatencyMilliseconds(model.latency_ms);
    const usageRounded = formatPrice(modelUsageCost);
    const usageExact = formatExactPrice(modelUsageCost);
    let usageDetail = DASH;
    if (usageRounded) {
        usageDetail =
            usageExact && usageExact !== usageRounded
                ? `${usageRounded} (${usageExact})`
                : usageRounded;
    }

    return (
        <article
            style={{
                border: "1px solid rgba(0, 0, 0, 0.14)",
                borderLeft: pinned
                    ? "3px solid #917aff"
                    : "1px solid rgba(0, 0, 0, 0.14)",
                borderRadius: 8,
                backgroundColor: pinned
                    ? "rgba(145, 122, 255, 0.04)"
                    : "var(--background)",
                padding: "0.65rem 0.75rem 0.25rem",
                display: "flex",
                flexDirection: "column",
                rowGap: "0.5rem",
            }}
        >
            <div
                style={{
                    display: "flex",
                    flexDirection: "row",
                    alignItems: "flex-start",
                    justifyContent: "space-between",
                    gap: "0.35rem",
                }}
            >
                <div
                    style={{
                        display: "flex",
                        flexDirection: "row",
                        alignItems: "baseline",
                        gap: "0.4rem",
                        minWidth: 0,
                        flex: "1 1 0",
                    }}
                >
                    {typeof model.rank === "number" && (
                        <span
                            style={{
                                flex: "0 0 auto",
                                fontSize: "0.8rem",
                                color: "rgba(0, 0, 0, 0.55)",
                                fontVariantNumeric: "tabular-nums",
                            }}
                        >
                            #{model.rank}
                        </span>
                    )}
                    <div
                        style={{
                            minWidth: 0,
                            fontSize: "1rem",
                            lineHeight: 1.3,
                            fontWeight: 500,
                            overflowWrap: "anywhere",
                        }}
                    >
                        {model.name && model.url_openrouter ? (
                            <Link
                                href={model.url_openrouter}
                                target="_blank"
                                rel="noopener noreferrer"
                            >
                                {model.name}
                            </Link>
                        ) : (
                            (model.name ?? model.id)
                        )}
                    </div>
                </div>
                <div
                    style={{
                        display: "flex",
                        flexDirection: "row",
                        alignItems: "center",
                        flex: "0 0 auto",
                        marginTop: "-0.375rem",
                        marginRight: "-0.375rem",
                    }}
                >
                    {model.is_open_weights === true && <OpenWeightsBadge />}
                    <IconButton
                        size="small"
                        aria-label={
                            pinned ? `Unpin ${model.id}` : `Pin ${model.id}`
                        }
                        aria-pressed={pinned}
                        onClick={() => {
                            onTogglePin(model.id);
                        }}
                        sx={{
                            flex: "0 0 auto",
                            width: 40,
                            height: 40,
                            color: pinned
                                ? "primary.main"
                                : "rgba(0, 0, 0, 0.54)",
                        }}
                    >
                        {pinned ? (
                            <PushPinIcon fontSize="small" />
                        ) : (
                            <PushPinOutlinedIcon fontSize="small" />
                        )}
                    </IconButton>
                </div>
            </div>

            <div
                style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
                    gap: "0.45rem 0.5rem",
                }}
            >
                {primarySlots.map((slot) => (
                    <MetricCell
                        key={slot.label}
                        label={slot.label}
                        value={slot.value}
                        highlighted={slot.highlighted}
                    />
                ))}
            </div>

            {expanded && (
                <div
                    style={{
                        borderTop: "1px solid rgba(0, 0, 0, 0.08)",
                        paddingTop: "0.55rem",
                        display: "grid",
                        gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
                        gap: "0.5rem 0.75rem",
                    }}
                >
                    <DetailRow
                        label="Input modalities"
                        fullWidth
                        value={
                            <div
                                style={{
                                    display: "flex",
                                    flexDirection: "row",
                                    alignItems: "center",
                                    flexWrap: "wrap",
                                    gap: "0.4rem",
                                }}
                            >
                                <InputModalityIcons
                                    modalities={model.input_modalities}
                                />
                                <span>
                                    {modalityText(
                                        model.input_modalities,
                                        INPUT_MODALITY_OPTIONS,
                                    )}
                                </span>
                            </div>
                        }
                    />
                    <DetailRow
                        label="Output modalities"
                        fullWidth
                        value={
                            <div
                                style={{
                                    display: "flex",
                                    flexDirection: "row",
                                    alignItems: "center",
                                    flexWrap: "wrap",
                                    gap: "0.4rem",
                                }}
                            >
                                <OutputModalityIcons
                                    modalities={model.output_modalities}
                                />
                                <span>
                                    {modalityText(
                                        model.output_modalities,
                                        OUTPUT_MODALITY_OPTIONS,
                                    )}
                                </span>
                            </div>
                        }
                    />
                    {breakdown && (
                        <DetailRow
                            label="FrontierCode 2.0 / Terminal-Bench 4.1"
                            fullWidth
                            value={breakdown}
                        />
                    )}
                    <DetailRow
                        label="Open weights"
                        value={formatOpenWeights(model.is_open_weights)}
                    />
                    <DetailRow
                        label="Size"
                        value={
                            sizeCompact ? `${sizeCompact} (${sizeExact})` : DASH
                        }
                    />
                    <DetailRow
                        label="Context length"
                        value={
                            contextCompact
                                ? `${contextCompact} (${contextExact})`
                                : DASH
                        }
                    />
                    <DetailRow
                        label="Latency"
                        value={
                            latencySec ? `${latencySec} (${latencyMs})` : DASH
                        }
                    />
                    {tokenMillions !== undefined && (
                        <DetailRow
                            label={`Usage cost (${formatTokenMillions(tokenMillions)}M, 90/10)`}
                            fullWidth
                            value={usageDetail}
                        />
                    )}
                    <DetailRow
                        label="Input cost ($/1M)"
                        value={inputPrice || DASH}
                    />
                    <DetailRow
                        label="Output cost ($/1M)"
                        value={outputPrice || DASH}
                    />
                    <DetailRow
                        label="Throughput"
                        value={formatThroughput(model.throughput) || DASH}
                    />
                    <DetailRow
                        label="Creator"
                        value={creatorLabel(model.creator, model.name) || DASH}
                    />
                    <DetailRow
                        label="Created"
                        value={
                            formatTimestamp(model.created ?? undefined) ?? DASH
                        }
                    />
                    <DetailRow
                        label="Knowledge cutoff"
                        value={
                            formatTimestamp(
                                model.knowledge_cutoff ?? undefined,
                            ) ?? DASH
                        }
                    />
                </div>
            )}

            <Button
                size="small"
                color="inherit"
                onClick={() => {
                    setExpanded((previous) => !previous);
                }}
                aria-expanded={expanded}
                endIcon={
                    expanded ? (
                        <ExpandLessIcon fontSize="small" />
                    ) : (
                        <ExpandMoreIcon fontSize="small" />
                    )
                }
                sx={{
                    width: "100%",
                    minHeight: 34,
                    textTransform: "none",
                    fontSize: "0.82rem",
                    color: "rgba(0, 0, 0, 0.62)",
                    borderTop: "1px solid rgba(0, 0, 0, 0.06)",
                    borderRadius: 0,
                    mt: 0.25,
                }}
            >
                {expanded ? "Hide details" : "Details"}
            </Button>
        </article>
    );
}

interface MobileModelListProperties {
    rows: readonly RankedModel[];
    pinnedIds: ReadonlySet<string>;
    onTogglePin: (id: string) => void;
    tokenMillions: number | undefined;
    activeSortField: string | undefined;
    emptyMessage: string;
    /** Changes when filters, sort, or reset change so pagination resets to page 1. */
    paginationResetKey: string;
    footer?: ReactNode;
}

export default function MobileModelList(
    properties: Readonly<MobileModelListProperties>,
) {
    const {
        rows,
        pinnedIds,
        onTogglePin,
        tokenMillions,
        activeSortField,
        emptyMessage,
        paginationResetKey,
        footer,
    } = properties;

    const scrollReference = useRef<HTMLDivElement>(null);
    const [pageState, setPageState] = useState<{ key: string; page: number }>({
        key: paginationResetKey,
        page: 1,
    });

    const totalPages = Math.max(1, Math.ceil(rows.length / MOBILE_PAGE_SIZE));
    const currentPage =
        pageState.key === paginationResetKey
            ? Math.min(pageState.page, totalPages)
            : 1;
    const startIndex = (currentPage - 1) * MOBILE_PAGE_SIZE;
    const pageRows = rows.slice(startIndex, startIndex + MOBILE_PAGE_SIZE);

    const goToPage = (nextPage: number) => {
        const clamped = Math.min(totalPages, Math.max(1, nextPage));
        setPageState({ key: paginationResetKey, page: clamped });
        scrollReference.current?.scrollTo({ top: 0 });
    };

    return (
        <div
            ref={scrollReference}
            className="mobile-scroll-pane"
            style={{
                flex: "1 1 0",
                minHeight: 0,
                width: "100%",
                paddingTop: "0.5rem",
                paddingBottom: "0.75rem",
            }}
        >
            <MuiFontSans style={{ width: "100%" }}>
                {rows.length === 0 ? (
                    <div
                        style={{
                            padding: "2.5rem 1rem",
                            textAlign: "center",
                            color: "rgba(0, 0, 0, 0.7)",
                        }}
                    >
                        <p style={{ margin: "0 auto", maxWidth: "24rem" }}>
                            {emptyMessage}
                        </p>
                    </div>
                ) : (
                    <>
                        <div
                            style={{
                                display: "flex",
                                flexDirection: "column",
                                rowGap: "0.6rem",
                            }}
                        >
                            {pageRows.map((model) => (
                                <ModelCard
                                    key={model.id}
                                    model={model}
                                    pinned={pinnedIds.has(model.id)}
                                    onTogglePin={onTogglePin}
                                    tokenMillions={tokenMillions}
                                    activeSortField={activeSortField}
                                />
                            ))}
                        </div>

                        {totalPages > 1 && (
                            <nav
                                aria-label="Model list pagination"
                                style={{
                                    display: "flex",
                                    flexDirection: "row",
                                    alignItems: "center",
                                    justifyContent: "space-between",
                                    gap: "0.5rem",
                                    marginTop: "0.85rem",
                                    paddingTop: "0.65rem",
                                    borderTop: "1px solid rgba(0, 0, 0, 0.08)",
                                }}
                            >
                                <Button
                                    variant="outlined"
                                    size="small"
                                    disabled={currentPage <= 1}
                                    startIcon={<ChevronLeftIcon />}
                                    onClick={() => {
                                        goToPage(currentPage - 1);
                                    }}
                                    sx={{
                                        minHeight: 40,
                                        textTransform: "none",
                                        px: 1.5,
                                    }}
                                >
                                    Prev
                                </Button>
                                <span
                                    style={{
                                        fontSize: "0.88rem",
                                        color: "rgba(0, 0, 0, 0.7)",
                                        fontVariantNumeric: "tabular-nums",
                                    }}
                                >
                                    Page {currentPage} of {totalPages}
                                </span>
                                <Button
                                    variant="outlined"
                                    size="small"
                                    disabled={currentPage >= totalPages}
                                    endIcon={<ChevronRightIcon />}
                                    onClick={() => {
                                        goToPage(currentPage + 1);
                                    }}
                                    sx={{
                                        minHeight: 40,
                                        textTransform: "none",
                                        px: 1.5,
                                    }}
                                >
                                    Next
                                </Button>
                            </nav>
                        )}
                    </>
                )}
            </MuiFontSans>

            {footer && (
                <div
                    style={{
                        marginTop: "1rem",
                        paddingTop: "0.65rem",
                        borderTop: "1px solid rgba(0, 0, 0, 0.08)",
                    }}
                >
                    {footer}
                </div>
            )}
        </div>
    );
}
