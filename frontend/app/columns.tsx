import { CombinedModel } from "@/app/client";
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
    formatTimestamp,
} from "@/app/utility";
import {
    InputModalityIcons,
    OutputModalityIcons,
    allInputModalityIconRowWidth,
} from "@/app/modality-icons";
import PushPinIcon from "@mui/icons-material/PushPin";
import PushPinOutlinedIcon from "@mui/icons-material/PushPinOutlined";
import { IconButton, Link, Tooltip } from "@mui/material";
import { GridColDef, GridRenderCellParams } from "@mui/x-data-grid";
import { ReactNode } from "react";

/**
 * Average Sans advance widths (units per em). Data Grid body text is 14px.
 * Header weight is synthesized, so the width adds a little slack.
 */
const GLYPH_UNITS: Record<string, number> = {
    " ": 270,
    "(": 350,
    ")": 350,
    "+": 523,
    "-": 355,
    ".": 165,
    ":": 166,
    "0": 587,
    "1": 369,
    "2": 520,
    "3": 531,
    "4": 515,
    "5": 506,
    "6": 552,
    "7": 477,
    "8": 567,
    "9": 551,
    A: 623,
    B: 553,
    C: 612,
    D: 693,
    E: 535,
    F: 494,
    G: 675,
    H: 695,
    I: 256,
    J: 271,
    K: 571,
    L: 459,
    M: 886,
    N: 731,
    O: 759,
    P: 523,
    Q: 759,
    R: 549,
    S: 512,
    T: 492,
    U: 660,
    V: 585,
    W: 873,
    X: 669,
    Y: 558,
    Z: 605,
    a: 475,
    b: 526,
    c: 412,
    d: 529,
    e: 473,
    f: 310,
    g: 469,
    h: 528,
    i: 245,
    j: 242,
    k: 459,
    l: 218,
    m: 811,
    n: 532,
    o: 513,
    p: 532,
    q: 526,
    r: 315,
    s: 384,
    t: 339,
    u: 530,
    v: 422,
    w: 652,
    x: 445,
    y: 424,
    z: 438,
};

const HEADER_FONT_PX = 14;
const HEADER_PADDING_PX = 20;
const HEADER_BORDER_PX = 2;
const SORT_ICON_PX = 30;
const HEADER_WEIGHT_SLACK = 1.08;
/** Grid cell padding is 10px on each side. */
const CELL_PADDING_PX = 20;
/** Name width covers this share of loaded cells. */
const CONTENT_FIT_SHARE = 0.9;
/**
 * Maximized Firefox on a 1080p screen: the page is 1920 CSS px wide.
 * The root layout pads `1em` (16px). The grid border is 1px per side.
 * The vertical scrollbar is 15px, and the rows overflow at this height.
 */
const PAGE_1080_COLUMN_WIDTH_PX = 1920 - 16 * 2 - 1 * 2 - 15;
/** Small pin button plus the cell's horizontal padding. */
const PIN_CONTROL_PX = 54;

function textUnits(label: string): number {
    let units = 0;
    for (const char of label) {
        units += GLYPH_UNITS[char] ?? 600;
    }
    return units;
}

function columnWidth(label: string, sortable: boolean): number {
    const text = (textUnits(label) * HEADER_FONT_PX) / 1000;
    const sortIcon = sortable ? SORT_ICON_PX : 0;
    return Math.ceil(
        text * HEADER_WEIGHT_SLACK +
            HEADER_PADDING_PX +
            HEADER_BORDER_PX +
            sortIcon,
    );
}

function textWidthPx(label: string): number {
    return (textUnits(label) * HEADER_FONT_PX) / 1000;
}

/** Smallest width that is at least `share` of the values. */
function widthCoveringShare(widths: readonly number[], share: number): number {
    if (widths.length === 0) {
        return 0;
    }
    const sorted = widths.toSorted((left, right) => left - right);
    const index = Math.min(
        sorted.length - 1,
        Math.max(0, Math.ceil(share * sorted.length) - 1),
    );
    return sorted[index] ?? 0;
}

function atLeast(column: GridColDef, floor: number): GridColDef {
    const width = Math.max(column.width ?? 0, column.minWidth ?? 0, floor);
    return { ...column, width, minWidth: width };
}

function nameContentWidth(models: readonly CombinedModel[]): number {
    if (models.length === 0) {
        return 0;
    }
    const text = widthCoveringShare(
        models.map((model) => textWidthPx(model.name ?? "")),
        CONTENT_FIT_SHARE,
    );
    return Math.ceil(text + CELL_PADDING_PX);
}

function inputContentWidth(): number {
    return Math.ceil(allInputModalityIconRowWidth() + CELL_PADDING_PX);
}

function fitContentColumns(
    source: GridColDef[],
    models: readonly CombinedModel[],
): GridColDef[] {
    const nameWidth = nameContentWidth(models);
    const inputWidth = inputContentWidth();
    return source.map((column) => {
        if (column.field === "name") {
            return atLeast(column, nameWidth);
        }
        if (column.field === "input_modalities") {
            return atLeast(column, inputWidth);
        }
        return column;
    });
}

/** Name keeps its content floor, then takes the leftover width of a 1080p page. */
function fillNameAt1080(columns: GridColDef[]): GridColDef[] {
    const name = columns.find((column) => column.field === "name");
    const floor = Math.max(name?.width ?? 0, name?.minWidth ?? 0);
    let others = 0;
    for (const column of columns) {
        if (column.field !== "name") {
            others += column.width ?? 0;
        }
    }
    const width = Math.max(floor, PAGE_1080_COLUMN_WIDTH_PX - others);
    return columns.map((column) =>
        column.field === "name" ? atLeast(column, width) : column,
    );
}

function fitHeader(column: GridColDef, floor = 0): GridColDef {
    const width = Math.max(
        columnWidth(column.headerName ?? "", column.sortable !== false),
        floor,
    );
    return { ...column, width, minWidth: width };
}

export type PinColumnControls = {
    pinnedIds: ReadonlySet<string>;
    onTogglePin: (id: string) => void;
};

function pinColumn(pins: PinColumnControls): GridColDef {
    return fitHeader(
        {
            field: "pin",
            headerName: "Pin",
            sortable: false,
            filterable: false,
            disableColumnMenu: true,
            align: "center",
            headerAlign: "center",
            display: "flex",
            renderCell: (parameters) => {
                const modelId = String(parameters.id);
                const pinned = pins.pinnedIds.has(modelId);
                return (
                    <IconButton
                        size="small"
                        aria-label={
                            pinned ? `Unpin ${modelId}` : `Pin ${modelId}`
                        }
                        aria-pressed={pinned}
                        onMouseDown={(event) => {
                            event.stopPropagation();
                        }}
                        onClick={(event) => {
                            event.stopPropagation();
                            pins.onTogglePin(modelId);
                        }}
                    >
                        {pinned ? (
                            <PushPinIcon fontSize="small" />
                        ) : (
                            <PushPinOutlinedIcon fontSize="small" />
                        )}
                    </IconButton>
                );
            },
        },
        PIN_CONTROL_PX,
    );
}

function rankColumn(): GridColDef {
    return fitHeader({
        field: "rank",
        headerName: "Rank",
        description: "Place in the current sort",
        type: "number",
        sortable: false,
        filterable: false,
        disableColumnMenu: true,
        align: "right",
        headerAlign: "right",
        valueGetter: (_value, row) =>
            typeof row.rank === "number" ? row.rank : undefined,
    });
}

function modalityColumn(
    field: "input_modalities" | "output_modalities",
    headerName: string,
): GridColDef {
    const Icons =
        field === "input_modalities" ? InputModalityIcons : OutputModalityIcons;
    return {
        field,
        headerName,
        description: `${headerName} modalities`,
        sortable: false,
        filterable: false,
        disableColumnMenu: true,
        display: "flex",
        renderCell: (parameters) => <Icons modalities={parameters.value} />,
    };
}

/** Cell text stays the formatted value; the tooltip is `formatExact` of the stored number. */
function renderExactTooltip(
    formatExact: (value: number | undefined) => string,
) {
    return function renderTooltip(parameters: GridRenderCellParams) {
        const title = formatExact(
            typeof parameters.value === "number" ? parameters.value : undefined,
        );
        return (
            <span
                title={title === "" ? undefined : title}
                style={{
                    display: "block",
                    width: "100%",
                    height: "100%",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                }}
            >
                {parameters.formattedValue}
            </span>
        );
    };
}

const renderFullValueTooltip = renderExactTooltip(formatReadableNumber);
const renderParameterCountTooltip = renderExactTooltip(formatParameterCount);

function benchmarkValue(parameters: GridRenderCellParams): ReactNode {
    const text = parameters.formattedValue;
    const url = parameters.row.url_artificial_analysis;
    if (text == null || text === "" || typeof url !== "string" || url === "") {
        return text;
    }
    return (
        <Link href={url} target="_blank" rel="noopener noreferrer">
            {text}
        </Link>
    );
}

function formatIndexPart(value: number): string {
    const formatted = formatNumber(value);
    return formatted == undefined ? "" : String(formatted);
}

/** `FrontierCode 2.0 / Terminal-Bench 4.1: 46.4 / 59.6` when both inputs are stored. */
function codingBreakdown(row: CombinedModel): string | undefined {
    const frontier = row.benchmark_coding_frontier;
    const terminal = row.benchmark_coding_terminal;
    if (typeof frontier !== "number" || typeof terminal !== "number") {
        return undefined;
    }
    return (
        "FrontierCode 2.0 / Terminal-Bench 4.1: " +
        `${formatIndexPart(frontier)} / ${formatIndexPart(terminal)}`
    );
}

const dataColumns: GridColDef[] = [
    {
        field: "name",
        headerName: "Name",
        renderCell: (parameters) => {
            const name = parameters.value;
            const url = parameters.row.url_openrouter;
            if (!name || !url) {
                return name;
            }
            return (
                <Link href={url} target="_blank" rel="noopener noreferrer">
                    {name}
                </Link>
            );
        },
    },
    modalityColumn("input_modalities", "Input"),
    modalityColumn("output_modalities", "Output"),
    {
        field: "is_open_weights",
        headerName: "Open Weights",
        type: "boolean",
    },
    {
        field: "parameters_b",
        headerName: "Size",
        description:
            "Thousands through 900,000 parameters (400k); millions through 900 million (500M); billions through 900 billion (410B); trillions above that (1T). 100-900 of a unit rounds to the nearest 10",
        type: "number",
        valueFormatter: formatParametersB,
        renderCell: renderParameterCountTooltip,
    },
    {
        field: "benchmark_or_intelligence_index",
        headerName: "Intelligence",
        description: "Artificial Analysis Intelligence Index (via OpenRouter)",
        type: "number",
        valueFormatter: formatNumber,
        renderCell: benchmarkValue,
    },
    {
        field: "benchmark_coding",
        headerName: "Coding",
        description: "60% FrontierCode 2.0 and 40% Terminal-Bench 4.1",
        type: "number",
        valueFormatter: formatNumber,
        cellClassName: "coding-breakdown-cell",
        renderCell: (parameters) => {
            const title = codingBreakdown(parameters.row);
            if (!title) {
                return benchmarkValue(parameters);
            }
            return (
                <Tooltip
                    title={title}
                    describeChild
                    placement="right"
                    slotProps={{
                        popper: {
                            modifiers: [
                                {
                                    name: "offset",
                                    options: { offset: [0, 8] },
                                },
                            ],
                        },
                        tooltip: {
                            sx: { maxWidth: "none", whiteSpace: "nowrap" },
                        },
                    }}
                >
                    <span
                        style={{
                            position: "absolute",
                            inset: 0,
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "flex-end",
                            padding: "0 10px",
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                        }}
                    >
                        {benchmarkValue(parameters)}
                    </span>
                </Tooltip>
            );
        },
    },
    {
        field: "benchmark_progress",
        headerName: "Progress",
        description:
            "Artificial Analysis Progress Index v1. One scale across benchmark generations. This release at its best measured effort. o3-mini (high) is 220 and GPT-5.5 (xhigh) is 320.",
        type: "number",
        valueFormatter: formatNumber,
        renderCell: benchmarkValue,
    },
    {
        field: "context_length",
        headerName: "Context Length",
        description:
            "Thousands through 900,000 tokens (130k; 100-900 of the unit rounds to the nearest 10); millions above that (1M)",
        type: "number",
        valueFormatter: formatContextLength,
        renderCell: renderFullValueTooltip,
    },
    {
        field: "pricing_input",
        headerName: "Input Cost",
        description:
            "Listed price per million input tokens for the chosen provider",
        type: "number",
        valueFormatter: formatPrice,
    },
    {
        field: "pricing_output",
        headerName: "Output Cost",
        description:
            "Listed price per million output tokens for the chosen provider",
        type: "number",
        valueFormatter: formatPrice,
    },
    {
        field: "throughput",
        headerName: "Throughput",
        description:
            "Median output tokens/sec (p50, last 30 minutes) for the chosen provider",
        type: "number",
        valueFormatter: formatNumber,
    },
    {
        field: "latency_ms",
        headerName: "Latency",
        description:
            "Median time to first token in seconds (p50, last 30 minutes) for the chosen provider",
        type: "number",
        valueFormatter: formatLatencySeconds,
        renderCell: renderExactTooltip(formatLatencyMilliseconds),
    },
    {
        field: "created",
        headerName: "Created",
        valueFormatter: formatTimestamp,
    },
    {
        field: "knowledge_cutoff",
        headerName: "Cutoff",
        description: "Knowledge Cutoff",
        valueFormatter: formatTimestamp,
    },
    {
        field: "creator",
        headerName: "Creator",
        valueGetter: (_value, row) => creatorLabel(row.creator, row.name),
    },
];

export const columns: GridColDef[] = dataColumns.map((column) =>
    fitHeader(column),
);

function usageCostColumn(tokenMillions: number): GridColDef<CombinedModel> {
    const amount = formatTokenMillions(tokenMillions);
    return {
        field: "usage_cost",
        headerName: `Cost (${amount}M)`,
        description: `Listed cost of ${amount} million tokens for the chosen provider (90% input / 10% output)`,
        type: "number",
        valueGetter: (_value, row) =>
            usageCost(tokenMillions, row.pricing_input, row.pricing_output),
        valueFormatter: formatPrice,
        renderCell: renderExactTooltip(formatExactPrice),
    };
}

/** Table columns, with a usage-cost column left of input cost when a token count is set. */
export function columnsForTokenMillions(
    tokenMillions: number | undefined,
    pins: PinColumnControls,
    showRank: boolean,
    models: readonly CombinedModel[],
): GridColDef[] {
    const fitted =
        tokenMillions === undefined
            ? columns
            : columnsWithUsageCost(tokenMillions);
    const contentColumns = fitContentColumns(fitted, models);
    const leading = showRank
        ? [pinColumn(pins), rankColumn()]
        : [pinColumn(pins)];
    return fillNameAt1080([...leading, ...contentColumns]);
}

function columnsWithUsageCost(tokenMillions: number): GridColDef[] {
    const pricingIndex = columns.findIndex(
        (column) => column.field === "pricing_input",
    );
    const costColumn = fitHeader(usageCostColumn(tokenMillions));
    return [
        ...columns.slice(0, pricingIndex),
        costColumn,
        ...columns.slice(pricingIndex),
    ];
}
