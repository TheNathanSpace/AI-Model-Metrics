"use client";

import { FilterHelp } from "@/app/filters/filter-option";
import { TableSortDirection, TableSortItem } from "@/app/filters/filter-query";
import { NAME_SEARCH_HELP } from "@/app/filters/model-filters";
import { MuiFontCasual, MuiFontSans } from "@/app/mui-font";
import { formatTokenMillions } from "@/app/usage-cost";
import ArrowDownwardIcon from "@mui/icons-material/ArrowDownward";
import ArrowUpwardIcon from "@mui/icons-material/ArrowUpward";
import CloseIcon from "@mui/icons-material/Close";
import PushPinIcon from "@mui/icons-material/PushPin";
import SearchIcon from "@mui/icons-material/Search";
import SwapVertIcon from "@mui/icons-material/SwapVert";
import TuneIcon from "@mui/icons-material/Tune";
import {
    Button,
    Chip,
    IconButton,
    InputAdornment,
    ListItemText,
    Menu,
    MenuItem,
    TextField,
    Typography,
} from "@mui/material";
import { type MouseEvent, type ReactNode, useMemo, useState } from "react";

type SortOption = {
    field: string;
    label: string;
    defaultDirection: TableSortDirection;
};

const BASE_SORT_OPTIONS: readonly SortOption[] = [
    {
        field: "benchmark_or_intelligence_index",
        label: "Intelligence",
        defaultDirection: "desc",
    },
    { field: "benchmark_coding", label: "Coding", defaultDirection: "desc" },
    {
        field: "benchmark_progress",
        label: "Progress",
        defaultDirection: "desc",
    },
    { field: "pricing_input", label: "Input Cost", defaultDirection: "asc" },
    { field: "pricing_output", label: "Output Cost", defaultDirection: "asc" },
    { field: "throughput", label: "Throughput", defaultDirection: "desc" },
    { field: "latency_ms", label: "Latency", defaultDirection: "asc" },
    {
        field: "context_length",
        label: "Context Length",
        defaultDirection: "desc",
    },
    { field: "parameters_b", label: "Size", defaultDirection: "desc" },
    {
        field: "is_open_weights",
        label: "Open Weights",
        defaultDirection: "desc",
    },
    { field: "created", label: "Created", defaultDirection: "desc" },
    { field: "knowledge_cutoff", label: "Cutoff", defaultDirection: "desc" },
    { field: "creator", label: "Creator", defaultDirection: "asc" },
    { field: "name", label: "Name", defaultDirection: "asc" },
];

export function sortOptionsForTokenMillions(
    tokenMillions: number | undefined,
): SortOption[] {
    if (tokenMillions === undefined) {
        return [...BASE_SORT_OPTIONS];
    }
    const costOption: SortOption = {
        field: "usage_cost",
        label: `Cost (${formatTokenMillions(tokenMillions)}M)`,
        defaultDirection: "asc",
    };
    const inputCostIndex = BASE_SORT_OPTIONS.findIndex(
        (option) => option.field === "pricing_input",
    );
    return [
        ...BASE_SORT_OPTIONS.slice(0, inputCostIndex),
        costOption,
        ...BASE_SORT_OPTIONS.slice(inputCostIndex),
    ];
}

interface MobileHeaderProperties {
    mobileGithubLink: ReactNode;
    nameQuery: string;
    onNameQueryChange: (value: string) => void;
    onReset: () => void;
    activePopupFilterCount: number;
    onOpenFilters: () => void;
    sortModel: readonly TableSortItem[];
    onSortModelChange: (next: TableSortItem[]) => void;
    tokenMillions: number | undefined;
    totalShownCount: number;
    pinnedCount: number;
    pinnedOnly: boolean;
    onTogglePinnedOnly: () => void;
}

export default function MobileHeader(
    properties: Readonly<MobileHeaderProperties>,
) {
    const {
        mobileGithubLink,
        nameQuery,
        onNameQueryChange,
        onReset,
        activePopupFilterCount,
        onOpenFilters,
        sortModel,
        onSortModelChange,
        tokenMillions,
        totalShownCount,
        pinnedCount,
        pinnedOnly,
        onTogglePinnedOnly,
    } = properties;

    const [sortAnchor, setSortAnchor] = useState<HTMLElement | undefined>();
    const sortOptions = useMemo(
        () => sortOptionsForTokenMillions(tokenMillions),
        [tokenMillions],
    );
    const activeSort = sortModel[0];
    const activeSortLabel = useMemo(() => {
        if (!activeSort) {
            return "Unsorted";
        }
        return (
            sortOptions.find((option) => option.field === activeSort.field)
                ?.label ?? activeSort.field
        );
    }, [activeSort, sortOptions]);

    const handleTitleClick = (event: MouseEvent<HTMLAnchorElement>) => {
        if (
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        ) {
            return;
        }
        event.preventDefault();
        onReset();
    };

    const handleSelectSortField = (option?: SortOption) => {
        setSortAnchor(undefined);
        if (option === undefined) {
            onSortModelChange([]);
            return;
        }
        if (activeSort?.field === option.field) {
            onSortModelChange([
                {
                    field: option.field,
                    sort: activeSort.sort === "asc" ? "desc" : "asc",
                },
            ]);
            return;
        }
        onSortModelChange([
            { field: option.field, sort: option.defaultDirection },
        ]);
    };

    const handleToggleDirection = () => {
        if (!activeSort) {
            return;
        }
        onSortModelChange([
            {
                field: activeSort.field,
                sort: activeSort.sort === "asc" ? "desc" : "asc",
            },
        ]);
    };

    return (
        <header
            style={{
                flex: "0 0 auto",
                display: "flex",
                flexDirection: "column",
                rowGap: "0.5rem",
                paddingBottom: "0.5rem",
                borderBottom: "1px solid rgba(0, 0, 0, 0.1)",
            }}
        >
            <div
                style={{
                    display: "flex",
                    flexDirection: "row",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "0.5rem",
                    minHeight: "40px",
                }}
            >
                <MuiFontCasual style={{ minWidth: 0 }}>
                    <Typography
                        component="a"
                        href="/"
                        onClick={handleTitleClick}
                        sx={{
                            fontSize: "1.65rem",
                            lineHeight: 1.15,
                            color: "inherit",
                            textDecoration: "none",
                            cursor: "pointer",
                            display: "inline-block",
                        }}
                    >
                        model metrics!!
                    </Typography>
                </MuiFontCasual>
                {mobileGithubLink || undefined}
            </div>

            <MuiFontSans style={{ width: "100%" }}>
                <TextField
                    size="small"
                    fullWidth
                    placeholder="Search models or slugs…"
                    value={nameQuery}
                    onChange={(event) => {
                        onNameQueryChange(event.target.value);
                    }}
                    sx={{
                        "& .MuiInputBase-input": {
                            fontSize: "1rem",
                            py: 0.75,
                        },
                    }}
                    slotProps={{
                        htmlInput: {
                            "aria-label": "Search models or slugs",
                            autoComplete: "off",
                        },
                        input: {
                            startAdornment: (
                                <InputAdornment position="start">
                                    <SearchIcon
                                        fontSize="small"
                                        color="action"
                                    />
                                </InputAdornment>
                            ),
                            endAdornment: (
                                <InputAdornment position="end">
                                    {nameQuery !== "" && (
                                        <IconButton
                                            size="small"
                                            aria-label="Clear search"
                                            onClick={() => {
                                                onNameQueryChange("");
                                            }}
                                            sx={{ p: 0.5 }}
                                        >
                                            <CloseIcon fontSize="small" />
                                        </IconButton>
                                    )}
                                    <FilterHelp
                                        label="Name search help"
                                        help={NAME_SEARCH_HELP}
                                    />
                                </InputAdornment>
                            ),
                        },
                    }}
                />
            </MuiFontSans>

            <MuiFontSans style={{ width: "100%" }}>
                <div
                    style={{
                        display: "flex",
                        flexDirection: "row",
                        alignItems: "center",
                        gap: "0.5rem",
                        width: "100%",
                    }}
                >
                    <Button
                        variant="outlined"
                        color="primary"
                        startIcon={<TuneIcon fontSize="small" />}
                        onClick={onOpenFilters}
                        sx={{
                            flex: "0 0 auto",
                            minHeight: 38,
                            textTransform: "none",
                            fontSize: "0.95rem",
                            color: "inherit",
                            borderColor: "primary.main",
                            backgroundColor:
                                activePopupFilterCount > 0
                                    ? "rgba(145, 122, 255, 0.12)"
                                    : "transparent",
                            px: 1.5,
                            whiteSpace: "nowrap",
                        }}
                    >
                        {activePopupFilterCount > 0
                            ? `Filters (${activePopupFilterCount})`
                            : "Filters"}
                    </Button>

                    <div
                        style={{
                            display: "flex",
                            flexDirection: "row",
                            alignItems: "center",
                            flex: "1 1 0",
                            minWidth: 0,
                            gap: "0.25rem",
                        }}
                    >
                        <Button
                            variant="outlined"
                            color="primary"
                            startIcon={<SwapVertIcon fontSize="small" />}
                            onClick={(event) => {
                                setSortAnchor(event.currentTarget);
                            }}
                            aria-haspopup="menu"
                            aria-expanded={Boolean(sortAnchor)}
                            sx={{
                                flex: "1 1 0",
                                minWidth: 0,
                                minHeight: 38,
                                textTransform: "none",
                                fontSize: "0.95rem",
                                color: "inherit",
                                borderColor: "rgba(0, 0, 0, 0.23)",
                                justifyContent: "flex-start",
                                px: 1.25,
                                "& .MuiButton-startIcon": {
                                    mr: 0.75,
                                    flex: "0 0 auto",
                                },
                            }}
                        >
                            <span
                                style={{
                                    overflow: "hidden",
                                    textOverflow: "ellipsis",
                                    whiteSpace: "nowrap",
                                }}
                            >
                                {activeSortLabel}
                            </span>
                        </Button>

                        {activeSort && (
                            <IconButton
                                aria-label={
                                    activeSort.sort === "desc"
                                        ? "Sorted descending; tap to sort ascending"
                                        : "Sorted ascending; tap to sort descending"
                                }
                                onClick={handleToggleDirection}
                                sx={{
                                    flex: "0 0 auto",
                                    width: 38,
                                    height: 38,
                                    border: "1px solid rgba(0, 0, 0, 0.23)",
                                    borderRadius: 1,
                                    color: "inherit",
                                }}
                            >
                                {activeSort.sort === "desc" ? (
                                    <ArrowDownwardIcon fontSize="small" />
                                ) : (
                                    <ArrowUpwardIcon fontSize="small" />
                                )}
                            </IconButton>
                        )}
                    </div>
                </div>
            </MuiFontSans>

            <Menu
                anchorEl={sortAnchor}
                open={Boolean(sortAnchor)}
                onClose={() => {
                    setSortAnchor(undefined);
                }}
                slotProps={{
                    paper: {
                        sx: {
                            maxHeight: "60dvh",
                            minWidth: 200,
                        },
                    },
                }}
            >
                {sortOptions.map((option) => {
                    const selected = activeSort?.field === option.field;
                    return (
                        <MenuItem
                            key={option.field}
                            selected={selected}
                            onClick={() => {
                                handleSelectSortField(option);
                            }}
                            sx={{
                                fontFamily: "var(--font-sans)",
                                minHeight: 42,
                            }}
                        >
                            <ListItemText
                                primary={option.label}
                                slotProps={{
                                    primary: {
                                        sx: {
                                            fontFamily: "var(--font-sans)",
                                            fontSize: "0.95rem",
                                        },
                                    },
                                }}
                            />
                            {selected && (
                                <span
                                    style={{
                                        marginLeft: "0.75rem",
                                        fontSize: "0.85rem",
                                        opacity: 0.75,
                                    }}
                                >
                                    {activeSort.sort === "desc" ? "↓" : "↑"}
                                </span>
                            )}
                        </MenuItem>
                    );
                })}
                <MenuItem
                    selected={!activeSort}
                    onClick={() => {
                        handleSelectSortField();
                    }}
                    sx={{
                        fontFamily: "var(--font-sans)",
                        minHeight: 42,
                    }}
                >
                    <ListItemText
                        primary="Unsorted"
                        slotProps={{
                            primary: {
                                sx: {
                                    fontFamily: "var(--font-sans)",
                                    fontSize: "0.95rem",
                                },
                            },
                        }}
                    />
                </MenuItem>
            </Menu>

            <MuiFontSans>
                <div
                    style={{
                        display: "flex",
                        flexDirection: "row",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: "0.5rem",
                        fontSize: "0.85rem",
                        color: "rgba(0, 0, 0, 0.65)",
                        minHeight: 24,
                    }}
                >
                    <span>
                        {totalShownCount.toLocaleString()}{" "}
                        {totalShownCount === 1 ? "model" : "models"}
                    </span>
                    {pinnedCount > 0 && (
                        <Chip
                            size="small"
                            icon={<PushPinIcon sx={{ fontSize: 14 }} />}
                            label={
                                pinnedOnly
                                    ? `Pinned only (${pinnedCount})`
                                    : `${pinnedCount} pinned`
                            }
                            color={pinnedOnly ? "primary" : "default"}
                            variant={pinnedOnly ? "filled" : "outlined"}
                            onClick={onTogglePinnedOnly}
                            sx={{
                                height: 24,
                                fontSize: "0.8rem",
                                fontFamily: "var(--font-sans)",
                            }}
                        />
                    )}
                </div>
            </MuiFontSans>
        </header>
    );
}
