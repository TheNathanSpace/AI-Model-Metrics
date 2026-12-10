"use client";

import { FilterBounds, ModelFiltersState } from "@/app/filters/filter-types";
import ModelFilters from "@/app/filters/model-filters";
import { MuiFontCasual, MuiFontSans } from "@/app/mui-font";
import CloseIcon from "@mui/icons-material/Close";
import { Button, Dialog, IconButton, Typography } from "@mui/material";
import { LocalizationProvider } from "@mui/x-date-pickers";
import { AdapterDayjs } from "@mui/x-date-pickers/AdapterDayjs";
import { Dispatch, SetStateAction } from "react";

interface MobileFiltersDialogProperties {
    open: boolean;
    onClose: () => void;
    bounds: FilterBounds;
    filters: ModelFiltersState;
    setFilters: Dispatch<SetStateAction<ModelFiltersState>>;
    tokenMillions: string;
    onTokenMillionsChange: (value: string) => void;
    onResetModifiers: () => void;
    resetKey: number;
    onPinFiltered: () => void;
    onClearPins: () => void;
    totalShownCount: number;
}

export default function MobileFiltersDialog(
    properties: Readonly<MobileFiltersDialogProperties>,
) {
    const {
        open,
        onClose,
        bounds,
        filters,
        setFilters,
        tokenMillions,
        onTokenMillionsChange,
        onResetModifiers,
        resetKey,
        onPinFiltered,
        onClearPins,
        totalShownCount,
    } = properties;

    const countText = `${totalShownCount.toLocaleString()} ${totalShownCount === 1 ? "model" : "models"}`;

    return (
        <Dialog
            open={open}
            onClose={onClose}
            fullScreen
            aria-labelledby="mobile-filters-title"
            slotProps={{
                paper: {
                    sx: {
                        display: "flex",
                        flexDirection: "column",
                        height: "100dvh",
                        maxHeight: "100dvh",
                        overflow: "hidden",
                        backgroundColor: "var(--background)",
                    },
                },
            }}
        >
            <div
                style={{
                    flex: "0 0 auto",
                    display: "flex",
                    flexDirection: "row",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "0.75rem",
                    paddingTop: "max(0.65rem, env(safe-area-inset-top))",
                    paddingRight: "max(0.75rem, env(safe-area-inset-right))",
                    paddingBottom: "0.65rem",
                    paddingLeft: "max(1rem, env(safe-area-inset-left))",
                    borderBottom: "1px solid rgba(0, 0, 0, 0.12)",
                }}
            >
                <div
                    style={{
                        display: "flex",
                        flexDirection: "row",
                        alignItems: "baseline",
                        gap: "0.6rem",
                        minWidth: 0,
                    }}
                >
                    <MuiFontCasual>
                        <Typography
                            id="mobile-filters-title"
                            component="h2"
                            sx={{ fontSize: "1.45rem", lineHeight: 1.15 }}
                        >
                            Filters
                        </Typography>
                    </MuiFontCasual>
                    <MuiFontSans>
                        <Typography
                            variant="body2"
                            sx={{ color: "rgba(0, 0, 0, 0.6)" }}
                        >
                            {countText}
                        </Typography>
                    </MuiFontSans>
                </div>

                <IconButton
                    aria-label="Close filters"
                    onClick={onClose}
                    sx={{ width: 40, height: 40 }}
                >
                    <CloseIcon />
                </IconButton>
            </div>

            <div
                className="mobile-scroll-pane"
                style={{
                    flex: "1 1 0",
                    minHeight: 0,
                    paddingTop: "0.5rem",
                    paddingRight: "max(1rem, env(safe-area-inset-right))",
                    paddingBottom: "1.5rem",
                    paddingLeft: "max(1rem, env(safe-area-inset-left))",
                }}
            >
                <LocalizationProvider dateAdapter={AdapterDayjs}>
                    <ModelFilters
                        compact
                        bounds={bounds}
                        filters={filters}
                        setFilters={setFilters}
                        tokenMillions={tokenMillions}
                        onTokenMillionsChange={onTokenMillionsChange}
                        onResetModifiers={onResetModifiers}
                        resetKey={resetKey}
                        onPinFiltered={onPinFiltered}
                        onClearPins={onClearPins}
                    />
                </LocalizationProvider>
            </div>

            <div
                style={{
                    flex: "0 0 auto",
                    paddingTop: "0.65rem",
                    paddingRight: "max(1rem, env(safe-area-inset-right))",
                    paddingBottom: "max(0.65rem, env(safe-area-inset-bottom))",
                    paddingLeft: "max(1rem, env(safe-area-inset-left))",
                    borderTop: "1px solid rgba(0, 0, 0, 0.12)",
                    backgroundColor: "var(--background)",
                }}
            >
                <MuiFontSans style={{ width: "100%" }}>
                    <Button
                        variant="contained"
                        color="primary"
                        fullWidth
                        onClick={onClose}
                        sx={{
                            minHeight: 44,
                            textTransform: "none",
                            fontSize: "1rem",
                            fontWeight: 500,
                            boxShadow: "none",
                        }}
                    >
                        Show {countText}
                    </Button>
                </MuiFontSans>
            </div>
        </Dialog>
    );
}
