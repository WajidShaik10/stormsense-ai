"""Writes families.json. All families are made up."""
import json, pathlib
NO = dict(in_danger="no", fire_or_gas="no", water_near_electrics="no", power_out="no", destroyed="no",
          cannot_sleep_there="no", needs_power_for_medical="no", water_feet=0, also=[], flood_covered="yes", wind_covered="yes")
def family(name, story, **facts): return {"name": name, "story": story, "facts": {**NO, **facts}}
FAMILIES = [
 family("The wet carpet", "Rain came under the door. The carpet is wet. Everyone is fine and the power is on.", water_feet=0.1, also=["wet_carpet_or_floor"]),
 family("The family upstairs", "3 feet of water downstairs, above the outlets. The power is still on. Everyone is safe and dry upstairs.", water_feet=3, water_near_electrics="yes"),
 family("The grandmother", "Only a little water, but the power is out. Grandmother uses an oxygen machine. Her backup tank is working.", water_feet=0.2, power_out="yes", needs_power_for_medical="yes"),
 family("The house is gone", "The storm took the walls and the roof. The family is safe in a school shelter.", water_feet=6, water_near_electrics="yes", power_out="yes", destroyed="yes", cannot_sleep_there="yes"),
 family("The trapped father", "A wall fell. Father is stuck under it and cannot move. The house is destroyed.", in_danger="yes", power_out="yes", destroyed="yes", cannot_sleep_there="yes", water_feet=1),
 family("Half a roof", "The caller says: half the roof is gone, I think we can stay, maybe. No one is hurt.", power_out="yes", destroyed="unsure", cannot_sleep_there="unsure", also=["part_of_roof_gone"]),
 family("Sleeping in the car", "1.5 feet of water. The toilet does not work, so they sleep in the car.", water_feet=1.5, power_out="yes", cannot_sleep_there="yes", also=["no_water_or_toilet"]),
 family("Exactly 2 feet", "The water is exactly 2 feet deep and reached the outlets. The power is out. They can sleep upstairs.", water_feet=2, water_near_electrics="yes", power_out="yes"),
 family("The bad phone line", "A little water. The power is out. The agent asked about medical equipment, but could not hear the answer.", water_feet=0.3, power_out="yes", needs_power_for_medical="unsure"),
 family("No flood cover", "2.5 feet of water. The power is out, and they can stay upstairs. Their policy does not cover flood.", water_feet=2.5, water_near_electrics="yes", power_out="yes", flood_covered="no"),
 family("Many small problems", "No power. The food went bad, the fence fell down, and the sofa got wet. The house itself is fine.", power_out="yes", also=["food_spoiled", "fence_or_shed", "furniture_damaged"]),
 family("The big tree", "A tree fell on the bedroom. The window is broken, and rain comes in. They can sleep in the other room.", power_out="yes", also=["tree_on_house", "windows_or_doors_broken", "roof_leak"]),
 family("The smell of gas", "The kitchen floor is wet, and there is a strong smell of gas.", fire_or_gas="yes", water_feet=0.5, also=["wet_carpet_or_floor"]),
 family("The dirty water", "Sewage came up through the toilet. No one is hurt. They say they can sleep upstairs.", also=["sewage_inside", "wet_carpet_or_floor"]),
 family("A week later", "The water is gone, but there is mold on the walls, and the heater got wet.", also=["mold", "heating_or_cooling_wet", "wet_walls"]),
 family("Everything at once", "3 feet of water, power out, half the roof gone, carpet and sofa ruined, and the car is under water. They cannot stay.", water_feet=3, water_near_electrics="yes", power_out="yes", cannot_sleep_there="yes", also=["part_of_roof_gone", "wet_carpet_or_floor", "furniture_damaged", "car_damaged"], wind_covered="unsure"),
]
if __name__ == "__main__":
    pathlib.Path(__file__).with_name("families.json").write_text(json.dumps(FAMILIES, indent=1))
