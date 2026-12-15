"use client";

import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import { ClickAwayListener, IconButton, Tooltip } from "@mui/material";
import { useEffect, useRef, useState } from "react";

function formatCostUsd(usd: number): string {
    return usd.toLocaleString(undefined, {
        style: "currency",
        currency: "USD",
        minimumFractionDigits: 2,
        maximumFractionDigits: 4,
    });
}

const metaPairStyle = {
    display: "inline-flex",
    alignItems: "baseline",
    columnGap: "0.85rem",
} as const;

const footerLinkStyle = {
    color: "#1976d2",
    textDecoration: "underline",
} as const;

const mcpCopyButtonStyle = {
    ...footerLinkStyle,
    background: "none",
    border: "none",
    padding: 0,
    fontSize: "inherit",
    lineHeight: "inherit",
    cursor: "pointer",
} as const;

const REFRESH_DATE_OPTIONS: Intl.DateTimeFormatOptions = {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
};

const TWO_DAYS_MS = 2 * 24 * 60 * 60 * 1000;

const staleRefreshStyle = {
    color: "#e67e22",
    fontWeight: 700,
} as const;

function parseRefreshDate(iso: string | null): Date | null {
    if (!iso) {
        return null;
    }
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) {
        return null;
    }
    return date;
}

function formatLocalRefresh(iso: string | null): string {
    const date = parseRefreshDate(iso);
    if (!date) {
        return "—";
    }
    return date.toLocaleString(undefined, REFRESH_DATE_OPTIONS);
}

function formatUtcRefreshTooltip(iso: string | null): string | undefined {
    const date = parseRefreshDate(iso);
    if (!date) {
        return undefined;
    }
    return date.toLocaleString(undefined, {
        ...REFRESH_DATE_OPTIONS,
        timeZone: "UTC",
        timeZoneName: "short",
    });
}

function refreshTooltip(
    lastRefreshAt: string | null,
    lastEnrichmentAt: string | null,
    enrichmentInProgress: boolean,
): string | undefined {
    const refreshUtc = formatUtcRefreshTooltip(lastRefreshAt);
    const enrichmentLine = lastEnrichmentAt
        ? `Last enrichment: ${formatLocalRefresh(lastEnrichmentAt)}`
        : "Last enrichment: none";
    const waitingLine = enrichmentInProgress
        ? "Enrichment in progress."
        : "Not waiting for enrichment.";
    const lines = [
        refreshUtc ? `Refresh (UTC): ${refreshUtc}` : undefined,
        enrichmentLine,
        waitingLine,
    ].filter((line): line is string => line !== undefined);
    return lines.join("\n");
}

function refreshWarningTooltip(
    attributes: string[],
    codingBenchmarkError: string | null,
    progressBenchmarkError: string | null,
): string {
    const lines = [
        codingBenchmarkError ?? undefined,
        progressBenchmarkError ?? undefined,
        attributes.length > 0
            ? "OpenRouter returned attributes this app does not model. They were ignored."
            : undefined,
        ...attributes,
    ];
    return lines
        .filter((line): line is string => line !== undefined)
        .join("\n");
}

function isRefreshOlderThanTwoDays(iso: string | null, nowMs: number): boolean {
    const date = parseRefreshDate(iso);
    if (!date) {
        return false;
    }
    return nowMs - date.getTime() > TWO_DAYS_MS;
}

export default function MetadataNote({
    loaded,
    costUsd,
    lastRefreshAt,
    lastEnrichmentAt,
    enrichmentInProgress,
    unknownAttributes,
    codingBenchmarkError,
    progressBenchmarkError,
    publicApiEnabled,
    mcpEnabled,
}: {
    loaded: boolean;
    costUsd: number;
    lastRefreshAt: string | null;
    lastEnrichmentAt: string | null;
    enrichmentInProgress: boolean;
    unknownAttributes: string[];
    codingBenchmarkError: string | null;
    progressBenchmarkError: string | null;
    publicApiEnabled: boolean;
    mcpEnabled: boolean;
}) {
    const [mcpCopied, setMcpCopied] = useState(false);
    const [warningOpen, setWarningOpen] = useState(false);
    const [refreshTooltipOpen, setRefreshTooltipOpen] = useState(false);
    const copyResetTimer = useRef<ReturnType<typeof setTimeout> | undefined>(
        undefined,
    );

    useEffect(() => {
        return () => {
            if (copyResetTimer.current !== undefined) {
                clearTimeout(copyResetTimer.current);
            }
        };
    }, []);

    const handleCopyMcpUrl = () => {
        const endpoint = `${globalThis.location.origin}/mcp`;
        void navigator.clipboard?.writeText(endpoint).then(
            () => {
                setMcpCopied(true);
                if (copyResetTimer.current !== undefined) {
                    clearTimeout(copyResetTimer.current);
                }
                copyResetTimer.current = setTimeout(() => {
                    setMcpCopied(false);
                    copyResetTimer.current = undefined;
                }, 2000);
            },
            () => {},
        );
    };

    const refreshStale =
        loaded && isRefreshOlderThanTwoDays(lastRefreshAt, Date.now());
    const costDisplay = loaded ? formatCostUsd(costUsd) : "…";
    const refreshDisplay = loaded ? formatLocalRefresh(lastRefreshAt) : "…";
    const refreshUtcTitle = loaded
        ? refreshTooltip(lastRefreshAt, lastEnrichmentAt, enrichmentInProgress)
        : undefined;

    return (
        <div
            style={{
                display: "flex",
                flexDirection: "row",
                flexWrap: "wrap",
                alignItems: "baseline",
                gap: "0.35rem 1.25rem",
                fontSize: "0.75rem",
                lineHeight: 1.35,
                opacity: 0.85,
            }}
        >
            <span
                style={
                    loaded && refreshStale
                        ? { ...metaPairStyle, ...staleRefreshStyle }
                        : metaPairStyle
                }
            >
                <span className="font-casual" style={{ fontSize: "1.1rem" }}>
                    Last refresh:
                </span>
                {refreshUtcTitle ? (
                    <ClickAwayListener
                        onClickAway={() => {
                            setRefreshTooltipOpen(false);
                        }}
                    >
                        <Tooltip
                            open={refreshTooltipOpen}
                            onOpen={() => {
                                setRefreshTooltipOpen(true);
                            }}
                            onClose={() => {
                                setRefreshTooltipOpen(false);
                            }}
                            title={refreshUtcTitle}
                            disableTouchListener
                            slotProps={{
                                tooltip: {
                                    sx: {
                                        maxWidth:
                                            "min(360px, calc(100vw - 32px))",
                                        whiteSpace: "pre-line",
                                    },
                                },
                            }}
                        >
                            <span
                                className="font-mono"
                                onClick={() => {
                                    setRefreshTooltipOpen(
                                        (previous) => !previous,
                                    );
                                }}
                                style={{ cursor: "default" }}
                            >
                                {refreshDisplay}.
                            </span>
                        </Tooltip>
                    </ClickAwayListener>
                ) : (
                    <span className="font-mono">{refreshDisplay}.</span>
                )}
                {loaded &&
                    (unknownAttributes.length > 0 ||
                        codingBenchmarkError ||
                        progressBenchmarkError) && (
                        <ClickAwayListener
                            onClickAway={() => {
                                setWarningOpen(false);
                            }}
                        >
                            <Tooltip
                                open={warningOpen}
                                onOpen={() => {
                                    setWarningOpen(true);
                                }}
                                onClose={() => {
                                    setWarningOpen(false);
                                }}
                                title={refreshWarningTooltip(
                                    unknownAttributes,
                                    codingBenchmarkError,
                                    progressBenchmarkError,
                                )}
                                enterDelay={200}
                                disableTouchListener
                                slotProps={{
                                    tooltip: {
                                        sx: {
                                            maxWidth:
                                                "min(360px, calc(100vw - 32px))",
                                            whiteSpace: "pre-line",
                                        },
                                    },
                                }}
                            >
                                <IconButton
                                    size="small"
                                    aria-label="Refresh warning"
                                    onClick={() => {
                                        setWarningOpen((previous) => !previous);
                                    }}
                                    sx={{ p: 0.25, alignSelf: "center" }}
                                >
                                    <WarningAmberIcon
                                        sx={{ fontSize: 16, color: "#e67e22" }}
                                    />
                                </IconButton>
                            </Tooltip>
                        </ClickAwayListener>
                    )}
            </span>
            <span style={metaPairStyle}>
                <span className="font-casual" style={{ fontSize: "1.1rem" }}>
                    Enrichment cost:
                </span>
                <span className="font-mono">{costDisplay}.</span>
            </span>
            {publicApiEnabled && (
                <span style={metaPairStyle}>
                    <span
                        className="font-casual"
                        style={{ fontSize: "1.1rem" }}
                    >
                        API:
                    </span>
                    <a
                        href="/api/v1/docs"
                        target="_blank"
                        rel="noopener noreferrer"
                        className="font-mono"
                        style={footerLinkStyle}
                    >
                        /api/v1/docs
                    </a>
                </span>
            )}
            {mcpEnabled && (
                <span style={metaPairStyle}>
                    <span
                        className="font-casual"
                        style={{ fontSize: "1.1rem" }}
                    >
                        MCP:
                    </span>
                    <Tooltip
                        title={
                            mcpCopied
                                ? "Copied MCP endpoint URL"
                                : "Streamable HTTP MCP endpoint. Click to copy URL."
                        }
                        enterDelay={200}
                    >
                        <button
                            type="button"
                            onClick={handleCopyMcpUrl}
                            aria-label="Copy MCP endpoint URL"
                            className="font-mono"
                            style={mcpCopyButtonStyle}
                        >
                            {mcpCopied ? "copied" : "/mcp"}
                        </button>
                    </Tooltip>
                </span>
            )}
        </div>
    );
}
