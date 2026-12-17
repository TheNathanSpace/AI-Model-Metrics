import { DataGrid, GridSortModel } from "@mui/x-data-grid";
import { CombinedModel } from "./client";
import { MuiFontSans } from "@/app/mui-font";
import { columnsForTokenMillions } from "@/app/columns";
import { parseTokenMillions } from "@/app/usage-cost";
import { LocalizationProvider } from "@mui/x-date-pickers";
import { AdapterDayjs } from "@mui/x-date-pickers/AdapterDayjs";
import MobileFiltersDialog from "@/app/filters/mobile-filters-dialog";
import ModelFilters from "@/app/filters/model-filters";
import {
    DEFAULT_TABLE_SORT,
    PageSearchQuery,
    parseTableQuery,
    serializeTableQuery,
    sortModelForTokenCount,
    TableQueryState,
    TableSortItem,
} from "@/app/filters/filter-query";
import {
    createInitialUserChoices,
    resolveFilters,
    UserFilterChoices,
} from "@/app/filters/filter-types";
import { orderFilteredModels } from "@/app/filters/order-models";
import { useModelFilters } from "@/app/filters/use-model-filters";
import { useSyncTableQuery } from "@/app/filters/use-sync-table-query";
import MobileHeader from "@/app/mobile-header";
import MobileModelList from "@/app/mobile-model-list";
import Titles from "@/app/titles";
import { useMediaQuery } from "@mui/material";
import { useCallback, useMemo, useState, type ReactNode } from "react";

const POPULATING_MESSAGE =
    "The models database is still being populated. Check back in a little (or maybe a lot) while.";

function countActivePopupFilters(
    choices: UserFilterChoices,
    tokenMillions: number | undefined,
): number {
    let count = 0;
    if (!choices.includeMissing) {
        count += 1;
    }
    if (choices.openWeightsOnly) {
        count += 1;
    }
    if (choices.pinnedOnly) {
        count += 1;
    }
    if (choices.creators.length > 0) {
        count += 1;
    }
    if (choices.inputModalities.length > 0) {
        count += 1;
    }
    if (choices.outputModalities.length > 0) {
        count += 1;
    }
    if (tokenMillions !== undefined) {
        count += 1;
    }
    const ranges = [
        choices.parametersB,
        choices.intelligenceIndex,
        choices.codingIndex,
        choices.progressIndex,
        choices.contextLength,
        choices.usageCost,
        choices.pricingInput,
        choices.pricingOutput,
        choices.throughput,
        choices.latencyMs,
        choices.creationDate,
        choices.knowledgeCutoff,
    ];
    for (const range of ranges) {
        if (range !== undefined) {
            count += 1;
        }
    }
    return count;
}

function makeNoRowsOverlay(message: string) {
    return function NoRowsOverlay() {
        return (
            <div
                className={"flex-center-everything"}
                style={{ padding: "1.5rem" }}
            >
                <p style={{ textAlign: "center", maxWidth: "28rem" }}>
                    {message}
                </p>
            </div>
        );
    };
}

function toTableSort(model: GridSortModel): TableSortItem[] {
    return model.flatMap((item) => {
        if (item.sort === "asc" || item.sort === "desc") {
            return [{ field: item.field, sort: item.sort }];
        }
        return [];
    });
}

export default function ModelTable({
    models,
    populating = false,
    initialQuery,
    githubLink,
    mobileGithubLink,
    mobileFooter,
}: {
    models: CombinedModel[];
    /** True while the first (or an in-flight) DB rebuild has nothing to show yet. */
    populating?: boolean;
    /** Query string from the first request, used to restore a shared setup. */
    initialQuery: PageSearchQuery;
    /** Server-rendered GitHub link. Omitted when the server hides it. */
    githubLink: ReactNode;
    /** Server-rendered icon-only GitHub link for the mobile header. */
    mobileGithubLink?: ReactNode;
    /** Footer rendered at the end of the scrollable mobile list. */
    mobileFooter?: ReactNode;
}) {
    const isMobile = useMediaQuery("(max-width: 899px)");
    const [filtersDialogOpen, setFiltersDialogOpen] = useState(false);
    const [initialSetup] = useState(() => {
        const parsed = parseTableQuery(initialQuery);
        return {
            ...parsed,
            sortModel: sortModelForTokenCount(
                parsed.sortModel,
                parseTokenMillions(parsed.tokenMillionsText),
            ),
        };
    });
    const [tokenMillionsText, setTokenMillionsText] = useState(
        initialSetup.tokenMillionsText,
    );
    const [sortModel, setSortModel] = useState(initialSetup.sortModel);
    const [pinnedIds, setPinnedIds] = useState(initialSetup.pinnedIds);
    const [gridRevision, setGridRevision] = useState(0);
    const [filterResetKey, setFilterResetKey] = useState(0);
    const tokenMillions = parseTokenMillions(tokenMillionsText);
    const pinnedIdSet = useMemo(() => new Set(pinnedIds), [pinnedIds]);
    const {
        bounds,
        filters,
        setFilters,
        filteredModels,
        userChoices,
        replaceUserChoices,
    } = useModelFilters(
        models,
        tokenMillions,
        initialSetup.choices,
        pinnedIdSet,
    );
    const restoreHistory = useCallback(
        (restored: TableQueryState) => {
            setTokenMillionsText(restored.tokenMillionsText);
            setSortModel(
                sortModelForTokenCount(
                    restored.sortModel,
                    parseTokenMillions(restored.tokenMillionsText),
                ),
            );
            setPinnedIds(restored.pinnedIds);
            replaceUserChoices(restored.choices);
            setFilterResetKey((key) => key + 1);
        },
        [replaceUserChoices],
    );
    useSyncTableQuery(
        {
            choices: userChoices,
            tokenMillionsText,
            sortModel,
            pinnedIds,
        },
        restoreHistory,
    );
    const togglePin = useCallback((id: string) => {
        setPinnedIds((previous) =>
            previous.includes(id)
                ? previous.filter((item) => item !== id)
                : [...previous, id],
        );
    }, []);
    const clearPins = useCallback(() => {
        setPinnedIds([]);
        setFilters((previous) => ({
            ...previous,
            pinnedOnly: false,
        }));
    }, [setFilters]);
    const resetModifiers = useCallback(() => {
        setFilters(resolveFilters(createInitialUserChoices(), bounds));
        setTokenMillionsText("");
        setSortModel(DEFAULT_TABLE_SORT.map((item) => ({ ...item })));
        setPinnedIds([]);
        setGridRevision((revision) => revision + 1);
        setFilterResetKey((key) => key + 1);
    }, [bounds, setFilters]);
    const pinFiltered = useCallback(() => {
        setPinnedIds((previous) => {
            const seen = new Set(previous);
            const next = [...previous];
            for (const model of filteredModels) {
                if (seen.has(model.id)) {
                    continue;
                }
                seen.add(model.id);
                next.push(model.id);
            }
            return next.length === previous.length ? previous : next;
        });
    }, [filteredModels]);
    const orderedRows = useMemo(
        () =>
            orderFilteredModels(
                models,
                filteredModels,
                pinnedIdSet,
                sortModel,
                tokenMillions,
            ),
        [models, filteredModels, pinnedIdSet, sortModel, tokenMillions],
    );
    const rows = useMemo(() => {
        if (sortModel.length === 0) {
            return orderedRows;
        }
        return orderedRows.map((model, index) => ({
            ...model,
            rank: index + 1,
        }));
    }, [orderedRows, sortModel]);
    const columns = useMemo(
        () =>
            columnsForTokenMillions(
                tokenMillions,
                {
                    pinnedIds: pinnedIdSet,
                    onTogglePin: togglePin,
                },
                sortModel.length > 0,
                models,
            ),
        [tokenMillions, pinnedIdSet, togglePin, sortModel.length, models],
    );
    const gridSortModel = useMemo(() => {
        const fields = new Set(columns.map((column) => column.field));
        return sortModel.filter((item) => fields.has(item.field));
    }, [columns, sortModel]);

    const emptyMessage = useMemo(() => {
        if (models.length === 0 && populating) {
            return POPULATING_MESSAGE;
        }
        if (models.length === 0) {
            return "No models loaded.";
        }
        return "No rows match your current filters.";
    }, [models.length, populating]);

    const handleTokenMillionsChange = useCallback((value: string) => {
        setTokenMillionsText(value);
        setSortModel((previous) =>
            sortModelForTokenCount(previous, parseTokenMillions(value)),
        );
    }, []);
    const activePopupFilterCount = useMemo(
        () => countActivePopupFilters(userChoices, tokenMillions),
        [userChoices, tokenMillions],
    );
    const mobilePaginationKey = useMemo(
        () =>
            `${serializeTableQuery({
                choices: userChoices,
                tokenMillionsText,
                sortModel,
                pinnedIds: [],
            })}:${gridRevision}`,
        [userChoices, tokenMillionsText, sortModel, gridRevision],
    );

    const noRowsOverlay = useMemo(
        () => makeNoRowsOverlay(emptyMessage),
        [emptyMessage],
    );

    if (isMobile) {
        return (
            <div
                className="mobile-only-shell"
                style={{
                    width: "100%",
                    height: "100%",
                    display: "flex",
                    flexDirection: "column",
                    minHeight: 0,
                }}
            >
                <MobileHeader
                    mobileGithubLink={mobileGithubLink}
                    nameQuery={filters.nameQuery}
                    onNameQueryChange={(nameQuery) => {
                        setFilters((previous) => ({
                            ...previous,
                            nameQuery,
                        }));
                    }}
                    onReset={resetModifiers}
                    activePopupFilterCount={activePopupFilterCount}
                    onOpenFilters={() => {
                        setFiltersDialogOpen(true);
                    }}
                    sortModel={sortModel}
                    onSortModelChange={setSortModel}
                    tokenMillions={tokenMillions}
                    totalShownCount={rows.length}
                    pinnedCount={pinnedIds.length}
                    pinnedOnly={filters.pinnedOnly}
                    onTogglePinnedOnly={() => {
                        setFilters((previous) => ({
                            ...previous,
                            pinnedOnly: !previous.pinnedOnly,
                        }));
                    }}
                />
                <MobileModelList
                    rows={rows}
                    pinnedIds={pinnedIdSet}
                    onTogglePin={togglePin}
                    tokenMillions={tokenMillions}
                    activeSortField={sortModel[0]?.field}
                    emptyMessage={emptyMessage}
                    paginationResetKey={mobilePaginationKey}
                    footer={mobileFooter}
                />
                <MobileFiltersDialog
                    open={filtersDialogOpen}
                    onClose={() => {
                        setFiltersDialogOpen(false);
                    }}
                    bounds={bounds}
                    filters={filters}
                    setFilters={setFilters}
                    tokenMillions={tokenMillionsText}
                    onTokenMillionsChange={handleTokenMillionsChange}
                    onResetModifiers={resetModifiers}
                    resetKey={filterResetKey}
                    onPinFiltered={pinFiltered}
                    onClearPins={clearPins}
                    totalShownCount={rows.length}
                />
            </div>
        );
    }

    return (
        <div
            className="desktop-only-shell"
            style={{
                width: "100%",
                height: "100%",
                display: "flex",
                flexDirection: "column",
                minHeight: 0,
                rowGap: "0.75rem",
            }}
        >
            <div
                style={{
                    flex: "1 1 0",
                    minHeight: 0,
                    display: "flex",
                    flexDirection: "row",
                    alignItems: "stretch",
                    containerType: "size",
                }}
            >
                <div
                    style={{
                        flex: "0 0 30%",
                        width: "30%",
                        minWidth: 0,
                        height: "100%",
                        overflow: "hidden",
                    }}
                >
                    <Titles onReset={resetModifiers} githubLink={githubLink} />
                </div>
                <div
                    style={{
                        flex: "1 1 70%",
                        width: "70%",
                        minWidth: 0,
                        height: "100%",
                        overflow: "auto",
                    }}
                >
                    <LocalizationProvider dateAdapter={AdapterDayjs}>
                        <ModelFilters
                            bounds={bounds}
                            filters={filters}
                            setFilters={setFilters}
                            tokenMillions={tokenMillionsText}
                            onTokenMillionsChange={handleTokenMillionsChange}
                            onResetModifiers={resetModifiers}
                            resetKey={filterResetKey}
                            onPinFiltered={pinFiltered}
                            onClearPins={clearPins}
                        />
                    </LocalizationProvider>
                </div>
            </div>
            <MuiFontSans style={{ flex: "1 1 0", minHeight: 0, width: "100%" }}>
                <DataGrid
                    key={gridRevision}
                    rows={rows}
                    sortingMode="server"
                    columns={columns}
                    getRowId={(row) => row.id}
                    autoHeight={false}
                    disableVirtualization
                    sx={{
                        height: "100%",
                        "& .MuiDataGrid-cell:focus, & .MuiDataGrid-cell:focus-within, & .MuiDataGrid-columnHeader:focus, & .MuiDataGrid-columnHeader:focus-within":
                            {
                                outline: "none !important",
                            },
                        "& .coding-breakdown-cell": {
                            position: "relative",
                        },
                    }}
                    sortModel={gridSortModel}
                    onSortModelChange={(model) => {
                        const next = toTableSort(model);
                        const fields = new Set(
                            columns.map((column) => column.field),
                        );
                        // A sort on a field with no column is applied to the rows.
                        // The grid would clear it.
                        if (
                            next.length === 0 &&
                            sortModel.some((item) => !fields.has(item.field))
                        ) {
                            return;
                        }
                        setSortModel(next);
                    }}
                    slots={{
                        noRowsOverlay: noRowsOverlay,
                        noResultsOverlay: noRowsOverlay,
                    }}
                />
            </MuiFontSans>
        </div>
    );
}
