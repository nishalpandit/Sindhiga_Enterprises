import { useEffect, useState, type ReactNode } from 'react';

export function SafeImage({
    src,
    alt,
    className,
    style,
    fallback,
    onError,
}: {
    src: string | null | undefined;
    alt: string;
    className?: string;
    style?: React.CSSProperties;
    fallback: ReactNode;
    onError?: () => void;
}) {
    const [broken, setBroken] = useState(false);

    useEffect(() => {
        setBroken(false);
    }, [src]);

    if (!src || broken) {
        return <>{fallback}</>;
    }

    return (
        <img
            src={src}
            alt={alt}
            className={className}
            style={style}
            onError={() => {
                setBroken(true);
                onError?.();
            }}
        />
    );
}

export function SafeThumbButton({
    src,
    alt,
    imgClassName,
    title,
    onOpen,
    fallback,
}: {
    src: string | null | undefined;
    alt: string;
    imgClassName?: string;
    title?: string;
    onOpen: () => void;
    fallback: ReactNode;
}) {
    const [broken, setBroken] = useState(false);

    useEffect(() => {
        setBroken(false);
    }, [src]);

    if (!src || broken) {
        return <>{fallback}</>;
    }

    return (
        <button type="button" className="thumb-btn" title={title} onClick={onOpen}>
            <img src={src} alt={alt} className={imgClassName} onError={() => setBroken(true)} />
        </button>
    );
}
