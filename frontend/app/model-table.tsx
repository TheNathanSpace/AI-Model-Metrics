import { DataGrid, GridSortModel } from "@mui/x-data-grid";
import { CombinedModel } from "./client";
import { MuiFontSans } from "@/app/mui-font";
import { columnsForTokenMillions } from "@/app/columns";
import { parseTokenMillions } from "@/app/usage-cost";
import { LocalizationProvider } from "@mui/x-date-pickers";
import { AdapterDayjs } from "@mui/x-date-pickers/AdapterDayjs";
import ModelFilters from "@/app/filters/model-filters";
import {
    DEFAULT_TABLE_SORT,
    PageSearchQuery,
    parseTableQuery,
    sortModelForTokenCount,
    TableQueryState,
    TableSortItem,
} from "@/app/filters/filter-query";
import {
    createInitialUserChoices,
    resolveFilters,
} from "@/app/filters/filter-types";
import { orderFilteredModels } from "@/app/filters/order-models";
import { useModelFilters } from "@/app/filters/use-model-filters";
import { useSyncTableQuery } from "@/app/filters/use-sync-table-query";
import Titles from "@/app/titles";
import { useCallback, useMemo, useState, type ReactNode } from "react";

const POPULATING_MESSAGE =
    "The models database is still being populated. Check back in a little (or maybe a lot) while.";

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
}: {
    models: CombinedModel[];
    /** True while the first (or an in-flight) DB rebuild has nothing to show yet. */
    populating?: boolean;
    /** Query string from the first request, used to restore a shared setup. */
    initialQuery: PageSearchQuery;
    /** Server-rendered GitHub link. Omitted when the server hides it. */
    githubLink: ReactNode;
}) {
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

    const emptyMessage = useMemo(() => {
        if (models.length === 0 && populating) {
            return POPULATING_MESSAGE;
        }
        if (models.length === 0) {
            return "No models loaded.";
        }
        return "No rows match your current filters.";
    }, [models.length, populating]);

    const noRowsOverlay = useMemo(
        () => makeNoRowsOverlay(emptyMessage),
        [emptyMessage],
    );

    return (
        <div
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
                            onTokenMillionsChange={(value) => {
                                setTokenMillionsText(value);
                                setSortModel((previous) =>
                                    sortModelForTokenCount(
                                        previous,
                                        parseTokenMillions(value),
                                    ),
                                );
                            }}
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
                    sortModel={sortModel}
                    onSortModelChange={(model) => {
                        setSortModel(toTableSort(model));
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
