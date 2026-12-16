import brightcodeLogo from '../assets/brightcode.png';

export function BrightcodeWatermark({ className = '' }: { className?: string }) {
    return (
        <div className={`brightcode-watermark ${className}`.trim()}>
            <span>Designed by</span>
            <a
                href="https://www.brightcodess.com/"
                target="_blank"
                rel="noopener noreferrer"
                aria-label="Designed by Brightcode"
            >
                <img src={brightcodeLogo} alt="Brightcode" />
            </a>
        </div>
    );
}
