# Offline verification

Status: PARTIAL. The Blackout model and local backend do not call cloud inference. The frontend contains an ArcGIS World Imagery tile URL in `src/components/GridMap.tsx`; no internet-disabled run was performed. The landing video is local. A static code scan and local build do not prove offline end-to-end behaviour.
