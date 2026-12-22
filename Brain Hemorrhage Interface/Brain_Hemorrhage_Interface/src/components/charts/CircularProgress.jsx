const CircularProgress = ({ percentage, color }) => {
    const radius = 30;
    const dashArray = radius * Math.PI * 2;
    const dashOffset = dashArray - (dashArray * percentage) / 100;

    return (
        <svg width="80" height="80" viewBox="0 0 80 80">
            <circle
                cx="40"
                cy="40"
                r={radius}
                strokeWidth="6px"
                stroke="#334155"
                fill="none"
            />
            <circle
                cx="40"
                cy="40"
                r={radius}
                strokeWidth="6px"
                stroke={color}
                fill="none"
                style={{
                    strokeDasharray: dashArray,
                    strokeDashoffset: dashOffset,
                    transition: "stroke-dashoffset 1s ease-in-out",
                    strokeLinecap: "round",
                    transform: "rotate(-90deg)",
                    transformOrigin: "50% 50%",
                }}
            />
            <text
                x="50%"
                y="50%"
                dy=".3em"
                textAnchor="middle"
                fill="white"
                fontSize="14px"
                fontWeight="bold"
            >
                %{percentage}
            </text>
        </svg>
    );
};

export default CircularProgress;
