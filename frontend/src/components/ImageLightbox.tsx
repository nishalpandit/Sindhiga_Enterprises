import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Package, X } from 'lucide-react';

function ThumbItem({
    src,
    alt,
    onOpen,
}: {
    src: string;
    alt: string;
    onOpen: () => void;
}) {
    const [broken, setBroken] = useState(false);

    useEffect(() => {
        setBroken(false);
    }, [src]);

    if (broken) {
        return (
            <span className="order-thumb-empty" aria-hidden="true">
                <Package size={18} />
            </span>
        );
    }

    return (
        <button
            type="button"
            className="thumb-btn"
            title="View full image"
            onClick={onOpen}
        >
            <img src={src} alt={alt} className="order-thumb" onError={() => setBroken(true)} />
        </button>
    );
}

export function ThumbStrip({
    images,
    alt,
    onOpen,
}: {
    images: string[];
    alt: string;
    onOpen: (index: number) => void;
}) {
    if (!images.length) {
        return (
            <span className="order-thumb-empty" aria-hidden="true">
                <Package size={18} />
            </span>
        );
    }
    return (
        <div className="thumb-strip">
            {images.map((src, i) => (
                <ThumbItem key={`${src}-${i}`} src={src} alt={alt} onOpen={() => onOpen(i)} />
            ))}
        </div>
    );
}

export function ImageLightbox({
    images,
    initialIndex = 0,
    title,
    onClose,
}: {
    images: string[];
    initialIndex?: number;
    title?: string;
    onClose: () => void;
}) {
    const [idx, setIdx] = useState(Math.min(Math.max(0, initialIndex), Math.max(0, images.length - 1)));

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onClose();
            if (images.length > 1 && e.key === 'ArrowRight') setIdx(i => (i + 1) % images.length);
            if (images.length > 1 && e.key === 'ArrowLeft') setIdx(i => (i - 1 + images.length) % images.length);
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [images.length, onClose]);

    if (!images.length) return null;
    const current = images[idx] ?? images[0];

    return (
        <div className="lightbox-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
            <div className="lightbox-card" onClick={e => e.stopPropagation()}>
                <div className="lightbox-head">
                    <div className="lightbox-title">
                        <strong>{title || 'Image preview'}</strong>
                        {images.length > 1 && <span className="count-pill">{idx + 1} / {images.length}</span>}
                    </div>
                    <button type="button" className="secondary" onClick={onClose}>
                        <X size={15} /> Close
                    </button>
                </div>
                <div className="lightbox-stage">
                    {images.length > 1 && (
                        <button
                            type="button"
                            className="lightbox-nav prev"
                            aria-label="Previous image"
                            onClick={() => setIdx(i => (i - 1 + images.length) % images.length)}
                        >
                            <ChevronLeft size={20} />
                        </button>
                    )}
                    <img src={current} alt={title || 'Full preview'} className="lightbox-img" />
                    {images.length > 1 && (
                        <button
                            type="button"
                            className="lightbox-nav next"
                            aria-label="Next image"
                            onClick={() => setIdx(i => (i + 1) % images.length)}
                        >
                            <ChevronRight size={20} />
                        </button>
                    )}
                </div>
                {images.length > 1 && (
                    <div className="lightbox-thumbs">
                        {images.map((src, i) => (
                            <button
                                key={`${src}-${i}`}
                                type="button"
                                className={`lightbox-thumb-btn ${i === idx ? 'active' : ''}`}
                                onClick={() => setIdx(i)}
                            >
                                <img src={src} alt={`Thumbnail ${i + 1}`} />
                            </button>
                        ))}
                    </div>
                )}
            </div>
        </div>
    );
}
