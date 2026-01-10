"""
Real-time wave monitoring application for Jupyter Notebooks.

This module provides the WaveMonitor class, which enables real-time visualization
of signal data from simulated or ESP32 serial sources, including time series,
power spectral density, and folded profiles.
"""
import asyncio, io
import matplotlib.pyplot as plt
from ipywidgets import (AppLayout, VBox, HTML, Layout, ToggleButton,
                        Image, Dropdown) #, TagsInput)

from beat.signal.signal import SimSignalHub, ESP32SerialHub


"""
Real-time wave monitoring application for Jupyter Notebooks.

This module provides the WaveMonitor class, which enables real-time visualization
of signal data from simulated or ESP32 serial sources, including time series,
power spectral density, and folded profiles.
"""

import asyncio, io
import matplotlib.pyplot as plt
from ipywidgets import (AppLayout, VBox, HTML, Layout, ToggleButton,
                        Image, Dropdown) #, TagsInput)

from beat.signal.signal import SimSignalHub, ESP32SerialHub


class WaveMonitor:
    """
    Real-time wave monitor app for Jupyter Notebooks.

    Provides a GUI for monitoring signal data from simulated or ESP32 sources,
    displaying time series, PSD, and folded profiles with controls for start/stop
    and mode selection. Automatically estimates periods and updates plots.

    Parameters
    ----------
    frequency_samples : float
        Number of frequency samples for period estimation (default: 10000).
    frame_dt : float
        Time interval between plot updates in seconds (default: 0.08).
    sim_kwargs : dict
        Keyword arguments for SimSignalHub initialization.
    esp_kwargs : dict
        Keyword arguments for ESP32SerialHub initialization.

    Attributes
    ----------
    sim_hub : SimSignalHub
        Simulated signal hub instance.
    esp_hub : ESP32SerialHub
        ESP32 serial hub instance.
    _current_hub : BaseSignalHub or None
        Currently active signal hub.
    frequency_samples : float
        Frequency samples for estimation.
    frame_dt : float
        Frame update interval.
    rtplot_fig, rtplot_ax, rtplot_line : matplotlib objects
        Time series plot components.
    rtplot_image : Image
        Time series plot image widget.
    rtplot_pane : VBox
        Time series plot pane.
    fftplot_fig, fftplot_ax, fftplot_line : matplotlib objects
        PSD plot components.
    fftplot_image : Image
        PSD plot image widget.
    fftplot_pane : VBox
        PSD plot pane.
    profile_fig, profile_ax, profile_line : matplotlib objects
        Folded profile plot components.
    profile_image : Image
        Folded profile plot image widget.
    profile_pane : VBox
        Folded profile plot pane.
    start_button : ToggleButton
        Start/stop monitoring button.
    mode_dropdown : Dropdown
        Mode selection dropdown.
    period_display : HTML
        Period display widget.
    control_pane : VBox
        Control widgets pane.
    gui : AppLayout
        Main GUI layout.
    """

    def __init__(
            self,
            frequency_samples: float = 10000,
            frame_dt: float = 0.5,
            sim_kwargs: dict = {},
            esp_kwargs: dict = {},
        ):
        """
        Initialize the wave monitor.

        Sets up signal hubs, plot figures, widgets, and GUI layout.

        Parameters
        ----------
        frequency_samples : float, optional
            Number of frequency samples (default: 10000).
        frame_dt : float, optional
            Frame update interval in seconds (default: 0.08).
        sim_kwargs : dict, optional
            SimSignalHub kwargs (default: {}).
        esp_kwargs : dict, optional
            ESP32SerialHub kwargs (default: {}).
        """
        self.sim_hub = SimSignalHub(**sim_kwargs)
        self.esp_hub = ESP32SerialHub(**esp_kwargs)
        self._current_hub = None

        self.frequency_samples = frequency_samples
        self.frame_dt = frame_dt

        (self.rtplot_fig,
         self.rtplot_ax,
         self.rtplot_line) = self._generate_hidden_fig(
             figsize=(13, 2.5), ylabel="Amplitude", xlabel="Time (s)")
        self.rtplot_image = Image(
            format='png',
            layout=Layout(width='99%', height='400px'))
        self.rtplot_pane = VBox(
            [self.rtplot_image],
            layout=Layout(width='100%', height='450px'))

        (self.fftplot_fig,
         self.fftplot_ax,
         self.fftplot_line) = self._generate_hidden_fig(
             figsize=(5, 2.5), #title="Power Spectral Density",
             ylabel="Power", xlabel="Frequency (Hz)")
        self.fftplot_image = Image(
            format='png',
            layout=Layout(width='99%', height='400px'))
        self.fftplot_pane = VBox(
            [self.fftplot_image],
            layout=Layout(width='100%', height='450px'))

        (self.profile_fig,
         self.profile_ax,
         self.profile_line) = self._generate_hidden_fig(
             figsize=(5, 2.5), #title="Folded Profile",
             ylabel="Mean Amplitude", xlabel="Phase")
        self.profile_image = Image(
            format='png',
            layout=Layout(width='99%', height='400px'))
        self.profile_pane = VBox(
            [self.profile_image],
            layout=Layout(width='100%', height='450px'))

        self._render_png(self.rtplot_fig, self.rtplot_image)
        self._render_png(self.fftplot_fig, self.fftplot_image)
        self._render_png(self.profile_fig, self.profile_image)

        self.start_button = ToggleButton(
            value=False,
            description='Start Monitoring',
            button_style='success',
            layout=Layout(width='180px', height='40px'))
        self.mode_dropdown = Dropdown(
            options=['Nice Pulsar', 'Model Pulsar'],
            value='Model Pulsar',
            description='Mode:',
            layout=Layout(width='180px', height='40px'))
        self.period_display = HTML("<h3>Spin Period: - s</h3>",
            layout=Layout(width='200px', height='30px'))
        self.control_pane = VBox(
            [self.start_button,
             self.mode_dropdown,
             self.period_display,
             ],
            layout=Layout(
                width='220px',
                height='450px',
                align_items='center',
                justify_content='flex-start',
                padding='10px'))

        self.gui = AppLayout(
            header=self.rtplot_pane,
            left_sidebar=self.fftplot_pane,
            center=self.profile_pane,
            right_sidebar=self.control_pane,
            footer=None,
            pane_widths=[0.5, 0.5, 0.1],
            pane_heights=[0.5, 0.5, 0.5],
            layout=Layout(width='100%', height='100%'),
        )

    @staticmethod
    def _generate_hidden_fig(figsize=(9, 3), title=None, ylabel=None,
                             xlabel=None, line_kwargs=None):
        """
        Generate a hidden matplotlib figure for plotting.

        Creates a figure with a line plot, sets labels and grid, then closes it
        for later rendering to PNG.

        Parameters
        ----------
        figsize : tuple, optional
            Figure size (default: (9, 3)).
        title : str, optional
            Plot title (default: None).
        ylabel : str, optional
            Y-axis label (default: None).
        xlabel : str, optional
            X-axis label (default: None).
        line_kwargs : dict, optional
            Keyword arguments for the plot line (default: {'color': 'blue', 'linewidth': 1.0}).

        Returns
        -------
        fig : plt.Figure
            Matplotlib figure.
        ax : plt.Axes
            Matplotlib axes.
        line : plt.Line2D
            Plot line object.
        """
        if line_kwargs is None:
            line_kwargs = {'color': 'blue',
                        'linewidth': 1.0}

        fig, ax = plt.subplots(figsize=figsize)
        # (line,) = ax.plot([], [], **line_kwargs)
        (line,) = ax.step([], [], **line_kwargs)

        if title is not None:
            ax.set_title(title)

        if ylabel is not None:
            ax.set_ylabel(ylabel)
        else:
            ax.set_ylabel("Y-axis")

        if xlabel is not None:
            ax.set_xlabel(xlabel)
        else:
            ax.set_xlabel("X-axis")

        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        plt.close(fig)
        return fig, ax, line

    @staticmethod
    def _render_png(fig: plt.Figure, img: Image):
        """
        Render a matplotlib figure to PNG and update an Image widget.

        Saves the figure to a BytesIO buffer and sets it as the image value.

        Parameters
        ----------
        fig : plt.Figure
            Matplotlib figure to render.
        img : Image
            Image widget to update.
        """
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
        img.value = buf.getvalue()

    async def _estimate_and_draw_plots(self):
        """
        Pull data, estimate period, and update all plots.

        Retrieves new data, computes PSD and folded profile if available,
        updates plot lines and limits, and renders PNGs for display.
        """
        await self._current_hub.pull()

        if self._current_hub.period_s is not None:
            seconds = 10*self._current_hub.period_s
        else:
            seconds = 10.0

        psd_result = self._current_hub.get_psd()
        fold_result = self._current_hub.get_folded()
        times, values = self._current_hub.get_timeseries(seconds = seconds)

        if times.size == 0 or values.size == 0:
            return

        self.rtplot_line.set_data(times, values)
        self.rtplot_ax.set_xlim(max(times.min(), 0), times.max())
        self.rtplot_ax.set_ylim(values.min()*0.8, values.max()*1.1)

        if psd_result is not None:
            self.fftplot_line.set_data(psd_result.f_hz, psd_result.pxx)
            self.fftplot_ax.set_xlim(psd_result.f_hz.min(), psd_result.f_hz.max())
            self.fftplot_ax.set_xlim(psd_result.f_hz.min(), 5) # hardcode as for now
            self.fftplot_ax.set_ylim(psd_result.pxx.min()*0.8, psd_result.pxx.max()*1.1)

            self.period_display.value = (
                f"<h3>Spin Period: {self._current_hub.period_s:.6f} s</h3>")
        else:
            self.period_display.value = "<h3>Spin Period: - s</h3>"

        if fold_result is not None:
            self.profile_line.set_data(fold_result.phase, fold_result.profile)
            self.profile_ax.set_xlim(fold_result.phase.min(), fold_result.phase.max())
            self.profile_ax.set_ylim(fold_result.profile.min()*0.8, fold_result.profile.max()*1.1)

        self._render_png(self.rtplot_fig, self.rtplot_image)
        self._render_png(self.fftplot_fig, self.fftplot_image)
        self._render_png(self.profile_fig, self.profile_image)

    def mode_changed(self, change):
        """
        Handle mode dropdown changes.

        Triggers asynchronous mode change when dropdown value changes.

        Parameters
        ----------
        change : dict
            Change event dictionary.
        """
        asyncio.create_task(self._async_mode_changed(change))

    async def _async_mode_changed(self, change):
        """
        Asynchronously handle mode change.

        Stops the old hub and starts the new one if monitoring is active.

        Parameters
        ----------
        change : dict
            Change event dictionary with 'old' and 'new' keys.
        """
        if self.start_button.value:
            # stop current hub
            mode = change['old']
            if mode == 'Nice Pulsar':
                await self.sim_hub.stop()
            elif mode == 'Model Pulsar':
                await self.esp_hub.stop()
            # start new hub
            mode = change['new']
            if mode == 'Nice Pulsar':
                self._current_hub = self.sim_hub
            elif mode == 'Model Pulsar':
                self._current_hub = self.esp_hub
            await self._current_hub.start()

    def start_stop(self, change):
        """
        Handle start/stop button changes.

        Triggers asynchronous start/stop when button value changes.

        Parameters
        ----------
        change : dict
            Change event dictionary.
        """
        asyncio.create_task(self._async_start_stop(change))

    async def _async_start_stop(self, change):
        """
        Asynchronously handle start/stop.

        Starts or stops the selected hub and updates button appearance.

        Parameters
        ----------
        change : dict
            Change event dictionary with 'new' key indicating button state.
        """
        if change['new']:
            self.start_button.description = 'Stop Monitoring'
            self.start_button.button_style = 'danger'
            mode = self.mode_dropdown.value
            if mode == 'Nice Pulsar':
                self._current_hub = self.sim_hub
            elif mode == 'Model Pulsar':
                self._current_hub = self.esp_hub
            await self._current_hub.start()
        else:
            self.start_button.description = 'Start Monitoring'
            self.start_button.button_style = 'success'
            mode = self.mode_dropdown.value
            if self._current_hub is not None:
                await self._current_hub.stop()        

    def connect_widgets(self):
        """
        Connect widget observers to event handlers.

        Sets up observers for start/stop button and mode dropdown.
        """
        self.start_button.observe(self.start_stop, names='value')
        self.mode_dropdown.observe(self.mode_changed, names='value')

    async def run(self):
        """
        Main event loop for updating plots.

        Continuously checks if monitoring is active and updates plots at frame_dt intervals.
        """
        while True:
            if self.start_button.value and self._current_hub is not None:
                await self._estimate_and_draw_plots()
            await asyncio.sleep(self.frame_dt)
