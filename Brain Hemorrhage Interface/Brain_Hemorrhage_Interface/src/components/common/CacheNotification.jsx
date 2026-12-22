const CacheNotification = ({ message }) => {
    if (!message) return null;

    return (
        <div className="cache-notification" role="status">
            {message}
        </div>
    );
};

export default CacheNotification;
