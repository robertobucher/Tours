#!/usr/bin/python3

from PyQt6.QtGui import QIcon, QAction
from PyQt6.QtCore import QFileInfo, Qt
from PyQt6.QtWidgets import QMainWindow, QApplication, QFileDialog, QMenuBar
from PyQt6 import QtCore, uic

from garmin_fit_sdk import Decoder, Stream
import datetime
import numpy as np
import sys
import os
import subprocess

try:
    path = os.environ.get('PYTOUR_DIR') + '/'
except:
    path = './'

form_class = uic.loadUiType(path + 'tours.ui')[0]

ALTITUDE_ERROR = 15

class MainWindow(QMainWindow, form_class):
    def __init__(self):
        QMainWindow.__init__(self)
        self.setupUi(self)
        self.setWindowTitle("Tours - Activity.fit")
        self.setFixedSize(500, 300)
        self.addActions()
        self.connectWidgets()
        self.rbFly.setChecked(True)
        self.rbHike.setChecked(False)
        self.rbSail.setChecked(False)
        self.tourName = "Activity.fit"
        self.baseName = 'Activity'
        self.statusBar.showMessage('Ready')

    def addActions(self):
        openFileAction = QAction(QIcon(path + 'fileopen.png'),
                                     '&Open', self,
                                     shortcut = 'Ctrl+O',
                                     statusTip = 'Open File',
                                     triggered = self.openFile)

        menubar = QMenuBar(self)
        self.setMenuBar(menubar)
        fileMenu = menubar.addMenu('&File')
        fileMenu.addAction(openFileAction)
        toolbarF = self.addToolBar('File')
        toolbarF.addAction(openFileAction)

    def connectWidgets(self):
        self.pbGenerate.clicked.connect(self.genFunction)
        self.pbLaunch.clicked.connect(self.launchFunction)
        self.rbFly.toggled.connect(self.rbFlyToggled)

    def openFile(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Open','.' , filter='*.fit')

        if filename != '':
            self.tourName = filename
            fi = QFileInfo(self.tourName)
            self.baseName = fi.baseName()
            self.setWindowTitle('Tours - ' + self.baseName)

    def rbFlyToggled(self):
        pass
        if self.rbFly.isChecked():
            self.lnTilt.setText('60')
        else:
            self.lnTilt.setText('90')

    def readCoords(self):
        coords = []
        for record in self.messages["record_mesgs"]:
            try:
                lat = record['position_lat'] * (180.0 / 2**31)
                lon = record['position_long'] * (180.0 / 2**31)
                ele = record['enhanced_altitude'] + ALTITUDE_ERROR # metri
                ts  = record.get('timestamp')    # datetime
                if isinstance(ts, datetime.datetime):
                    ts = ts.isoformat()

                speed = record.get('speed')  # m/s
                hr = record.get('heart_rate')
                coords.append((lon, lat, ele, ts))
            except:
                continue
        return coords

    def writeHeader(self, f):
        f.write("""<?xml version="1.0" encoding="UTF-8"?>\n""")
        f.write("""<kml xmlns="http://www.opengis.net/kml/2.2"
        xmlns:gx="http://www.google.com/kml/ext/2.2">\n""")
        f.write("<Document>\n")

    def setStyleIconFly(self, f):
        icon = path+'para.png'
        f.write('     <Style id="pathStyle">\n')
        f.write("      <IconStyle>\n")
        f.write("        <Icon>\n")
        f.write("          <href>"+icon+"</href>\n")
        f.write("        </Icon>\n")
        f.write("        <scale>1.5</scale>\n")
        f.write("      </IconStyle>\n")
        f.write("        <LabelStyle> <scale>0</scale> </LabelStyle>\n")
        f.write("        <LineStyle>\n")
        f.write("           <color>ff0000ff</color>\n")
        f.write("           <width>5</width>\n")
        f.write("        </LineStyle>\n")
        f.write("     </Style>\n")

    def setStyleNoIcon(self, f):
        f.write('     <Style id="pathStyle">\n')
        f.write("        <LabelStyle> <scale>0</scale> </LabelStyle>\n")
        f.write("        <IconStyle> <scale>0</scale> </IconStyle>\n")
        f.write("        <LineStyle>\n")
        f.write("           <color>ff0000ff</color>\n")
        f.write("           <width>5</width>\n")
        f.write("        </LineStyle>\n")
        f.write("     </Style>\n")

    def genFlyKLM(self, coords):
        kml_file = self.baseName + ".kml"
        with open(kml_file, "w", encoding="utf-8") as f:
            self.writeHeader(f)
            f.write("  <name>Tour Garmin FlyTo</name>\n")
            self.setStyleIconFly(f)
            f.write("  <Placemark>\n")
            f.write("    <name>Attività Garmin</name>\n")
            f.write("    <styleUrl>#pathStyle</styleUrl>")
            f.write("    <gx:Track>\n")
            f.write("      <altitudeMode>absolute</altitudeMode>\n")
            for lon, lat, ele, ts in coords:
                f.write(f"      <when>{ts}</when>\n")
                f.write(f"      <gx:coord>{lon} {lat} {ele}</gx:coord>\n")
            f.write("    </gx:Track>\n")
            f.write("  </Placemark>\n")
            f.write("</Document>\n</kml>\n")
            f.close()

    def genFlyCameraKLM(self, coords):
        camera_heading = 0     # direzione
        camera_tilt = float(self.lnTilt.text())
        camera_range = float(self.lnRange.text())

        flyto_interval = 5  # prendi un punto ogni 5 punti per il FlyTo
        flyto_duration = 1.0  # durata in secondi tra FlyTo
        kml_file = self.baseName + "_CameraFly.kml"
        with open(kml_file, "w", encoding="utf-8") as f:
            self.writeHeader(f)
            f.write("  <name>Tour Garmin Camera</name>\n")
            self.setStyleNoIcon(f)
            f.write("  <gx:Tour>\n")
            f.write("    <name>Tour Automatico</name>\n")
            f.write("    <gx:Playlist>\n")

            # FlyTo ogni flyto_interval punti
            for i in range(0, len(coords), flyto_interval):
                lon, lat, ele, *_ = coords[i]
                try:
                    lon_prev, lat_prev, _, _ = coords[i-1]
                    camera_heading = self.calcola_heading(lat_prev, lon_prev, lat, lon)
                except:
                    camera_heading = 0
                f.write("      <gx:FlyTo>\n")
                f.write(f"        <gx:duration>{flyto_duration}</gx:duration>\n")
                f.write("        <gx:flyToMode>smooth</gx:flyToMode>\n")
                f.write("        <Camera>\n")
                f.write(f"          <longitude>{lon}</longitude>\n")
                f.write(f"          <latitude>{lat}</latitude>\n")
                f.write(f"          <altitude>{ele}</altitude>\n")  # altezza camera sopra il terreno
                f.write(f"          <heading>{camera_heading}</heading>\n")
                f.write(f"          <tilt>{camera_tilt}</tilt>\n")
                f.write(f"          <range>{camera_range}</range>\n")
                f.write("          <altitudeMode>absolute</altitudeMode>\n")
                f.write("        </Camera>\n")
                f.write("      </gx:FlyTo>\n")

            f.write("    </gx:Playlist>\n")
            f.write("  </gx:Tour>\n")

            f.write("</Document>\n</kml>\n")

    def genFly(self):
        coords = self.readCoords()
        self.genFlyKLM(coords)
        self.genFlyCameraKLM(coords)
        self.statusBar.showMessage('Generated Fly and Camera KLM file(s)')

    def genTour(self, coords):
        kml_file = self.baseName + ".kml"
        with open(kml_file, "w", encoding="utf-8") as f:
            self.writeHeader(f)
            f.write("  <name>Tour Garmin</name>\n")
            self.setStyleNoIcon(f)
            f.write("  <Placemark>\n")
            f.write("    <name>Attività Garmin</name>\n")
            f.write("    <styleUrl>#pathStyle</styleUrl>")
            f.write("    <gx:Track>\n")
            f.write("      <altitudeMode>relativeToGround</altitudeMode>\n")
            for lon, lat, ele, ts in coords:
                f.write(f"      <when>{ts}</when>\n")
                f.write(f"      <gx:coord>{lon} {lat} 1.6</gx:coord>\n")
            f.write("    </gx:Track>\n")
            f.write("  </Placemark>\n")
            f.write("</Document>\n</kml>\n")
            f.close()

    def genTourCamera(self, coords):
        camera_heading = 0     # direzione
        camera_tilt = float(self.lnTilt.text())
        camera_range = float(self.lnRange.text())

        flyto_interval = 5  # prendi un punto ogni 5 punti per il FlyTo
        flyto_duration = 1.0  # durata in secondi tra FlyTo
        kml_file = self.baseName + "_CameraFly.kml"
        with open(kml_file, "w", encoding="utf-8") as f:
            self.writeHeader(f)
            f.write("  <name>Tour Garmin Camera</name>\n")
            self.setStyleNoIcon(f)
            f.write("  <gx:Tour>\n")
            f.write("    <name>Tour Automatico</name>\n")
            f.write("    <gx:Playlist>\n")

            # FlyTo ogni flyto_interval punti
            for i in range(0, len(coords), flyto_interval):
                lon, lat, ele, *_ = coords[i]
                ele = 1.5
                try:
                    lon_prev, lat_prev, _, _ = coords[i-1]
                    camera_heading = self.calcola_heading(lat_prev, lon_prev, lat, lon)
                except:
                    camera_heading = 0
                f.write("      <gx:FlyTo>\n")
                f.write(f"        <gx:duration>{flyto_duration}</gx:duration>\n")
                f.write("        <gx:flyToMode>smooth</gx:flyToMode>\n")
                f.write("        <Camera>\n")
                f.write(f"          <longitude>{lon}</longitude>\n")
                f.write(f"          <latitude>{lat}</latitude>\n")
                f.write(f"          <altitude>{ele}</altitude>\n")  # altezza camera sopra il terreno
                f.write(f"          <heading>{camera_heading}</heading>\n")
                f.write(f"          <tilt>{camera_tilt}</tilt>\n")
                f.write(f"          <range>{camera_range}</range>\n")
                f.write("          <altitudeMode>relativeToGround</altitudeMode>\n")
                f.write("        </Camera>\n")
                f.write("      </gx:FlyTo>\n")

            f.write("    </gx:Playlist>\n")
            f.write("  </gx:Tour>\n")

            f.write("</Document>\n</kml>\n")

    def genHike(self):
        coords = self.readCoords()
        self.genTour(coords)
        self.genTourCamera(coords)
        self.statusBar.showMessage('Generated Fly and Camera KLM file(s)')

    def genFunction(self):
        try:
            self.statusBar.showMessage('Generating KLM...')
            stream = Stream.from_file(self.tourName)
            decoder = Decoder(stream)
            self.messages, errors = decoder.read()

            if self.rbFly.isChecked():
                self.genFly()
            elif self.rbHike.isChecked():
                self.genHike()
            else:
                self.genHike()
        except:
            self.statusBar.showMessage('Generating KLM failed!')

    def launchFunction(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Open','.' , filter='*.kml')
        if filename != '':
            cmd = 'xdg-open ' + filename
            subprocess.run(cmd, shell=True, check=True)

    def calcola_heading(self, lat1, lon1, lat2, lon2):
        """
        Calcola l'angolo di heading (rotta) in gradi tra due punti GPS.
        I valori di input (latitudine, longitudine) devono essere in gradi.
        Il valore di ritorno (heading) è in gradi, da 0 a 360.
        """

        # Converte i gradi in radianti
        lat1_rad = np.radians(lat1)
        lon1_rad = np.radians(lon1)
        lat2_rad = np.radians(lat2)
        lon2_rad = np.radians(lon2)

        # Differenza di longitudine
        delta_lon = lon2_rad - lon1_rad

        # Calcolo del numeratore e del denominatore per atan2
        y = np.sin(delta_lon) * np.cos(lat2_rad)
        x = np.cos(lat1_rad) * np.sin(lat2_rad) - np.sin(lat1_rad) * np.cos(lat2_rad) * np.cos(delta_lon)

        # Calcolo dell'angolo in radianti
        initial_bearing = np.atan2(y, x)

        # Converte l'angolo da radianti a gradi e lo normalizza tra 0 e 360
        initial_bearing_deg = np.degrees(initial_bearing)
        heading = (initial_bearing_deg + 360) % 360

        return heading

app = QApplication(sys.argv)
frame = MainWindow()
frame.show()
sys.exit(app.exec())
