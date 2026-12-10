import HelpOutlineIcon from "@mui/icons-material/HelpOutlined";
import {
    Box,
    ClickAwayListener,
    IconButton,
    Tooltip,
    Typography,
} from "@mui/material";
import { ReactNode, useState } from "react";
import { MuiFontCasual } from "@/app/mui-font";
import { toTitleCase } from "@/app/utility";

interface FilterOptionParameters {
    name: string;
    children: React.ReactNode;
    /** Optional help shown on a circled ? after the label. */
    help?: ReactNode;
}

export function FilterHelp({
    label,
    help,
}: Readonly<{
    label: string;
    help: ReactNode;
}>) {
    const [open, setOpen] = useState(false);

    return (
        <ClickAwayListener
            onClickAway={() => {
                setOpen(false);
            }}
        >
            <span style={{ display: "inline-flex" }}>
                <Tooltip
                    open={open}
                    onClose={() => {
                        setOpen(false);
                    }}
                    onOpen={() => {
                        setOpen(true);
                    }}
                    title={help}
                    enterDelay={200}
                    disableTouchListener
                    slotProps={{
                        tooltip: {
                            sx: {
                                maxWidth: "min(320px, calc(100vw - 32px))",
                                whiteSpace: "pre-line",
                            },
                        },
                    }}
                >
                    <IconButton
                        size="small"
                        aria-label={label}
                        sx={{ p: 0.25 }}
                        onMouseDown={(event) => {
                            event.preventDefault();
                            event.stopPropagation();
                        }}
                        onClick={(event) => {
                            event.preventDefault();
                            event.stopPropagation();
                            setOpen((previous) => !previous);
                        }}
                    >
                        <HelpOutlineIcon sx={{ fontSize: 16 }} />
                    </IconButton>
                </Tooltip>
            </span>
        </ClickAwayListener>
    );
}

export default function FilterOption(
    parameters: Readonly<FilterOptionParameters>,
) {
    function formatName(): string {
        return `${toTitleCase(parameters.name)}:`;
    }

    return (
        <div className="w-full break-inside-avoid">
            <div className={"left-aligned pt-4 pl-1 pr-1 w-full"}>
                <Box
                    sx={{
                        display: "flex",
                        flexDirection: { xs: "column", md: "row" },
                        alignItems: { xs: "stretch", md: "center" },
                        rowGap: { xs: 0.5, md: 0 },
                        width: "100%",
                    }}
                >
                    <Box
                        sx={{
                            flex: { xs: "0 0 auto", md: "0 0 25%" },
                            minWidth: 0,
                        }}
                    >
                        <MuiFontCasual>
                            <div className="flex flex-row items-center gap-0.5">
                                <Typography
                                    variant="body1"
                                    sx={{
                                        overflowWrap: "break-word",
                                        lineHeight: 1.15,
                                    }}
                                >
                                    {formatName()}
                                </Typography>
                                {parameters.help !== undefined && (
                                    <FilterHelp
                                        label={`${toTitleCase(parameters.name)} search help`}
                                        help={parameters.help}
                                    />
                                )}
                            </div>
                        </MuiFontCasual>
                    </Box>
                    <Box
                        className="min-w-0"
                        sx={{
                            flex: { xs: "1 1 auto", md: "0 0 75%" },
                            width: { xs: "100%", md: "auto" },
                        }}
                    >
                        {parameters.children}
                    </Box>
                </Box>
            </div>
        </div>
    );
}
