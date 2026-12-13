"""
Module 1: Target Queue Generator
Processes the official postal dataset, filters by state/district/pincode,
deduplicates pincodes, calculates centroid coordinates, and yields structured target tasks.
"""
import os
import urllib.parse
from dataclasses import dataclass, asdict
from typing import List, Optional, Dict, Any, Generator
import pandas as pd
from config import DEFAULT_CSV_PATHS, TRACKS

@dataclass
class TargetTask:
    pincode: int
    district: str
    state: str
    latitude: float
    longitude: float
    track: str
    keyword: str
    query_string: str
    maps_search_url: str
    category: str = ""

class TargetGenerator:
    def __init__(self, csv_path: Optional[str] = None):
        self.csv_path = self._resolve_csv_path(csv_path)
        self._df: Optional[pd.DataFrame] = None
        self._pincode_centroids: Optional[pd.DataFrame] = None

    def _resolve_csv_path(self, explicit_path: Optional[str]) -> str:
        if explicit_path and os.path.exists(explicit_path):
            return explicit_path
        for candidate in DEFAULT_CSV_PATHS:
            if os.path.exists(candidate):
                return candidate
        raise FileNotFoundError(
            f"Could not locate postal CSV file. Searched candidates: {DEFAULT_CSV_PATHS}"
        )

    def load_and_preprocess(self) -> pd.DataFrame:
        """
        Loads CSV, cleans coordinates, groups by pincode to compute centroid lat/long.
        """
        if self._pincode_centroids is not None:
            return self._pincode_centroids

        # Read CSV with proper types
        df = pd.read_csv(
            self.csv_path,
            dtype={"pincode": str},
            usecols=lambda c: c.lower() in [
                "statename", "district", "pincode", "officename", "latitude", "longitude"
            ],
            low_memory=False
        )

        # Standardize column names to lowercase
        df.columns = [c.lower() for c in df.columns]

        # Clean pincode to integer
        df["pincode"] = pd.to_numeric(df["pincode"], errors="coerce")
        df = df.dropna(subset=["pincode"])
        df["pincode"] = df["pincode"].astype(int)

        # Clean coordinates: convert 'NA', 'null', empty strings to NaN, then to float
        df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
        df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")

        # Filter out NaN, zero, or out-of-bounds coordinates (India bbox roughly: Lat 6 to 38, Lon 68 to 98)
        valid_coords = (
            df["latitude"].notna() &
            df["longitude"].notna() &
            (df["latitude"] > 6.0) & (df["latitude"] < 38.0) &
            (df["longitude"] > 68.0) & (df["longitude"] < 98.0)
        )
        df_valid = df[valid_coords].copy()

        # Clean strings
        df_valid["statename"] = df_valid["statename"].fillna("").astype(str).str.strip().str.title()
        df_valid["district"] = df_valid["district"].fillna("").astype(str).str.strip().str.title()
        df_valid["district"] = df_valid["district"].replace({"Ahmadabad": "Ahmedabad"})

        # Group by pincode to calculate centroid lat/long and pick primary district/state
        grouped = df_valid.groupby("pincode").agg(
            latitude=("latitude", "mean"),
            longitude=("longitude", "mean"),
            district=("district", lambda x: x.mode()[0] if not x.empty else ""),
            statename=("statename", lambda x: x.mode()[0] if not x.empty else ""),
            office_count=("officename", "count")
        ).reset_index()

        self._pincode_centroids = grouped
        return self._pincode_centroids

    def get_target_queue(
        self,
        track: str,
        state: Optional[str] = None,
        district: Optional[str] = None,
        pincodes: Optional[List[int]] = None,
        keywords: Optional[List[str]] = None,
        limit_pincodes: Optional[int] = None
    ) -> List[TargetTask]:
        """
        Filters pincodes by criteria and constructs target tasks for each keyword in track.
        """
        if track not in TRACKS:
            raise ValueError(f"Unknown track: {track}. Available tracks: {list(TRACKS.keys())}")

        df = self.load_and_preprocess()

        # Apply state filter
        if state:
            df = df[df["statename"].str.contains(state.strip(), case=False, na=False)]

        # Apply district filter
        if district:
            df = df[df["district"].str.contains(district.strip(), case=False, na=False)]

        # Apply specific pincodes filter
        if pincodes:
            df = df[df["pincode"].isin(pincodes)]

        if limit_pincodes and limit_pincodes > 0:
            df = df.head(limit_pincodes)

        # Keywords to use
        if track == "CUSTOM":
            active_keywords = [kw.strip() for kw in (keywords or []) if isinstance(kw, str) and kw.strip()]
            if not active_keywords:
                return []
        else:
            track_cfg = TRACKS[track]
            raw_keywords = keywords if keywords else track_cfg["keywords"]
            active_keywords = [kw.strip() for kw in raw_keywords if isinstance(kw, str) and kw.strip()]

        tasks: List[TargetTask] = []
        for _, row in df.iterrows():
            pincode = int(row["pincode"])
            dist = str(row["district"])
            st = str(row["statename"])
            lat = float(row["latitude"])
            lon = float(row["longitude"])

            for kw in active_keywords:
                # Query keyword anchored to coordinate viewport (@lat,lon,14z)
                encoded_query = urllib.parse.quote_plus(kw)
                maps_url = f"https://www.google.com/maps/search/{encoded_query}/@{lat:.6f},{lon:.6f},14z?hl=en&entry=ttu"

                task = TargetTask(
                    pincode=pincode,
                    district=dist,
                    state=st,
                    latitude=lat,
                    longitude=lon,
                    track=track,
                    keyword=kw,
                    query_string=f"{kw} in {pincode} ({dist})",
                    maps_search_url=maps_url,
                    category=kw
                )
                tasks.append(task)

        return tasks

    def generate_targets(
        self,
        track: str,
        state: Optional[str] = None,
        district: Optional[str] = None,
        pincodes: Optional[List[int]] = None,
        keywords: Optional[List[str]] = None,
        limit_pincodes: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Generates target task dictionaries (including `track` and `category`) for the given track and keywords.
        """
        tasks = self.get_target_queue(
            track=track,
            state=state,
            district=district,
            pincodes=pincodes,
            keywords=keywords,
            limit_pincodes=limit_pincodes
        )
        return [asdict(t) for t in tasks]

if __name__ == "__main__":
    tg = TargetGenerator()
    print("Loading and preprocessing postal dataset...")
    df_pincodes = tg.load_and_preprocess()
    print(f"Total valid unique pincodes with coordinates: {len(df_pincodes)}")
    
    # Test sample queue generation
    sample_tasks = tg.get_target_queue(track="WEB_DEV", district="Pune", limit_pincodes=2)
    print(f"Generated {len(sample_tasks)} tasks for Pune:")
    for t in sample_tasks[:3]:
        print(f"[{t.track}] {t.query_string} -> {t.maps_search_url}")
