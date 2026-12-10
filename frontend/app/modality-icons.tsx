import {
    INPUT_MODALITY_OPTIONS,
    OUTPUT_MODALITY_OPTIONS,
} from "@/app/filters/modality-options";
import { toTitleCase } from "@/app/utility";
import { Tooltip } from "@mui/material";
import { ReactNode } from "react";

/**
 * Lucide paths (ISC). Same glyphs OpenRouter uses for modalities.
 * Colors match OpenRouter. Transcription and embeddings are darker so they
 * stay visible on the white table.
 */
const ICON_SIZE = 16;
const ICON_GAP_PX = 2;

const MODALITY_COLOR: Record<string, string> = {
    text: "#0088FE",
    image: "#2E8B57",
    file: "#DAA520",
    audio: "#7B68EE",
    video: "#FF4500",
    speech: "#FF69B4",
    embeddings: "#B44AAD",
    rerank: "#6B8E23",
    transcription: "#0F8F8A",
};

function Icon({ color, children }: { color: string; children: ReactNode }) {
    return (
        <svg
            width={ICON_SIZE}
            height={ICON_SIZE}
            viewBox="0 0 24 24"
            fill="none"
            stroke={color}
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden={true}
        >
            {children}
        </svg>
    );
}

const MODALITY_ICON: Record<string, ReactNode> = {
    text: (
        <Icon color={MODALITY_COLOR.text}>
            <path d="M12 4v16" />
            <path d="M4 7V5a1 1 0 0 1 1-1h14a1 1 0 0 1 1 1v2" />
            <path d="M9 20h6" />
        </Icon>
    ),
    image: (
        <Icon color={MODALITY_COLOR.image}>
            <rect width="18" height="18" x="3" y="3" rx="2" ry="2" />
            <circle cx="9" cy="9" r="2" />
            <path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21" />
        </Icon>
    ),
    file: (
        <Icon color={MODALITY_COLOR.file}>
            <path d="M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z" />
            <path d="M14 2v5a1 1 0 0 0 1 1h5" />
        </Icon>
    ),
    audio: (
        <Icon color={MODALITY_COLOR.audio}>
            <path d="M2 10v3" />
            <path d="M6 6v11" />
            <path d="M10 3v18" />
            <path d="M14 8v7" />
            <path d="M18 5v13" />
            <path d="M22 10v3" />
        </Icon>
    ),
    video: (
        <Icon color={MODALITY_COLOR.video}>
            <path d="m16 13 5.223 3.482a.5.5 0 0 0 .777-.416V7.87a.5.5 0 0 0-.752-.432L16 10.5" />
            <rect x="2" y="6" width="14" height="12" rx="2" />
        </Icon>
    ),
    speech: (
        <Icon color={MODALITY_COLOR.speech}>
            <path d="M8.8 20v-4.1l1.9.2a2.3 2.3 0 0 0 2.164-2.1V8.3A5.37 5.37 0 0 0 2 8.25c0 2.8.656 3.054 1 4.55a5.8 5.8 0 0 1 .029 2.758L2 20" />
            <path d="M19.8 17.8a7.5 7.5 0 0 0 .003-10.603" />
            <path d="M17 15a3.5 3.5 0 0 0-.025-4.975" />
        </Icon>
    ),
    embeddings: (
        <Icon color={MODALITY_COLOR.embeddings}>
            <path d="M2.97 12.92A2 2 0 0 0 2 14.63v3.24a2 2 0 0 0 .97 1.71l3 1.8a2 2 0 0 0 2.06 0L12 19v-5.5l-5-3z" />
            <path d="m7 16.5-4.74-2.85" />
            <path d="m7 16.5 5-3" />
            <path d="M7 16.5v5.17" />
            <path d="M12 13.5V19l3.97 2.38a2 2 0 0 0 2.06 0l3-1.8a2 2 0 0 0 .97-1.71v-3.24a2 2 0 0 0-.97-1.71L17 10.5z" />
            <path d="m17 16.5-5-3" />
            <path d="m17 16.5 4.74-2.85" />
            <path d="M17 16.5v5.17" />
            <path d="M7.97 4.42A2 2 0 0 0 7 6.13v4.37l5 3 5-3V6.13a2 2 0 0 0-.97-1.71l-3-1.8a2 2 0 0 0-2.06 0z" />
            <path d="M12 8 7.26 5.15" />
            <path d="m12 8 4.74-2.85" />
            <path d="M12 13.5V8" />
        </Icon>
    ),
    rerank: (
        <Icon color={MODALITY_COLOR.rerank}>
            <path d="m21 16-4 4-4-4" />
            <path d="M17 20V4" />
            <path d="m3 8 4-4 4 4" />
            <path d="M7 4v16" />
        </Icon>
    ),
    transcription: (
        <Icon color={MODALITY_COLOR.transcription}>
            <path d="M12 19v3" />
            <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
            <rect x="9" y="2" width="6" height="13" rx="3" />
        </Icon>
    ),
};

function modalityNames(value: unknown): string[] {
    if (!Array.isArray(value)) {
        return [];
    }
    return value.filter((item): item is string => typeof item === "string");
}

function shownModalities(
    modalities: unknown,
    order: readonly string[],
): string[] {
    const present = new Set(modalityNames(modalities));
    return order.filter(
        (name) => present.has(name) && MODALITY_ICON[name] !== undefined,
    );
}

/** Width of the input-modality icon row, before cell padding. */
function inputModalityIconRowWidth(modalities: unknown): number {
    const count = shownModalities(modalities, INPUT_MODALITY_OPTIONS).length;
    if (count === 0) {
        return 0;
    }
    return count * ICON_SIZE + (count - 1) * ICON_GAP_PX;
}

/** Width of all five input modality icons, before cell padding. */
export function allInputModalityIconRowWidth(): number {
    return inputModalityIconRowWidth(INPUT_MODALITY_OPTIONS);
}

/** Icons in option order. Tooltip is the modality names. */
export function ModalityIcons({
    modalities,
    order,
}: {
    modalities: unknown;
    order: readonly string[];
}) {
    const shown = shownModalities(modalities, order);
    if (shown.length === 0) {
        return <span />;
    }
    const label = shown.map((name) => toTitleCase(name)).join(", ");
    return (
        <Tooltip title={label}>
            <span
                aria-label={label}
                style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: ICON_GAP_PX,
                }}
            >
                {shown.map((name) => (
                    <span key={name} style={{ display: "inline-flex" }}>
                        {MODALITY_ICON[name]}
                    </span>
                ))}
            </span>
        </Tooltip>
    );
}

export function InputModalityIcons({ modalities }: { modalities: unknown }) {
    return (
        <ModalityIcons modalities={modalities} order={INPUT_MODALITY_OPTIONS} />
    );
}

export function OutputModalityIcons({ modalities }: { modalities: unknown }) {
    return (
        <ModalityIcons
            modalities={modalities}
            order={OUTPUT_MODALITY_OPTIONS}
        />
    );
}
