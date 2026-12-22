export const getSliceControlsPresentation = ({ isFocused, requestedOpen }) => ({
  drawerOpen: Boolean(isFocused || requestedOpen),
  placement: isFocused ? "left" : "right",
  toggleVisible: !isFocused,
});

export const toggleSliceControls = (isOpen) => !isOpen;
