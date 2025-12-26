"""
Docstring for beat.notebook.app


"""
import asyncio, io
import matplotlib.pyplot as plt
from ipywidgets import (AppLayout, VBox, HTML, Layout, ToggleButton,
                        Image, Dropdown) #, TagsInput)

from beat.signal.signal import SimSignalHub, ESP32SerialHub


class WaveMonitor:
    """
    Real-time wave monitor app
    1. Simulated signal source ("Nice Pulsar")
    2. ESP32 serial signal source ("Model Pulsar")
    3. Real-time plotting of time series, FFT, and folded profile
    4. Start/stop and mode selection controls
    5. Period estimation and updating plots accordingly
    6. Designed for Jupyter Notebook environment

    Parameters
    ----------
    frequency_samples : float
        Number of frequency samples for period estimation.
    frame_dt : float
        Time interval between frames in seconds.
    sim_kwargs : dict
        Keyword arguments for SimSignalHub.
    esp_kwargs : dict
        Keyword arguments for ESP32SerialHub.
    """
    def __init__(
            self,
            frequency_samples: float = 10000,
            frame_dt: float = 0.08,
            sim_kwargs: dict = {},
            esp_kwargs: dict = {},
        ):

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
            value='Nice Pulsar',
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
        Generate PNG image from matplotlib figure
        """
        if line_kwargs is None:
            line_kwargs = {'color': 'blue',
                        'linewidth': 1.0}

        fig, ax = plt.subplots(figsize=figsize)
        (line,) = ax.plot([], [], **line_kwargs)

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
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=120, bbox_inches="tight")
        img.value = buf.getvalue()

    async def _estimate_and_draw_plots(self):
        """
        estimate periods and draw plots
        """
        await self._current_hub.pull()

        if self._current_hub.period_s is not None:
            seconds = 10*self._current_hub.period_s
        else:
            seconds = 1.0

        psd_result = self._current_hub.get_psd()
        fold_result = self._current_hub.get_folded()
        times, values = self._current_hub.get_timeseries(seconds = seconds)

        if times.size == 0 or values.size == 0:
            return

        self.rtplot_line.set_data(times, values)
        self.rtplot_ax.set_xlim(max(times.min(), 0), times.max())
        self.rtplot_ax.set_ylim(values.min()*1.1, values.max()*1.1)

        if psd_result is not None:
            self.fftplot_line.set_data(psd_result.f_hz, psd_result.pxx)
            self.fftplot_ax.set_xlim(psd_result.f_hz.min(), psd_result.f_hz.max())
            self.fftplot_ax.set_ylim(psd_result.pxx.min()*1.1, psd_result.pxx.max()*1.1)

            self.period_display.value = (
                f"<h3>Spin Period: {self._current_hub.period_s:.6f} s</h3>")
        else:
            self.period_display.value = "<h3>Spin Period: - s</h3>"

        if fold_result is not None:
            self.profile_line.set_data(fold_result.phase, fold_result.profile)
            self.profile_ax.set_xlim(fold_result.phase.min(), fold_result.phase.max())
            self.profile_ax.set_ylim(fold_result.profile.min()*1.1, fold_result.profile.max()*1.1)

        self._render_png(self.rtplot_fig, self.rtplot_image)
        self._render_png(self.fftplot_fig, self.fftplot_image)
        self._render_png(self.profile_fig, self.profile_image)

    def mode_changed(self, change):
        """
        connect mode dropdown to underlying functions
        """
        asyncio.create_task(self._async_mode_changed(change))

    async def _async_mode_changed(self, change):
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
        connect start/stop button to underlying functions
        """
        asyncio.create_task(self._async_start_stop(change))

    async def _async_start_stop(self, change):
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
        connect widgets to underlying functions
        """
        self.start_button.observe(self.start_stop, names='value')
        self.mode_dropdown.observe(self.mode_changed, names='value')

    async def run(self):
        """
        main loop to update plots
        """
        while True:
            if self.start_button.value and self._current_hub is not None:
                await self._estimate_and_draw_plots()
            await asyncio.sleep(self.frame_dt)
