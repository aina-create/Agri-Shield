
# 1. Store animal information

detection = {
    "species": "Elephant",
    "confidence": 0.94,
    "animal_count": 2
}

# 2. Check identification confidence

if detection["confidence"] >= 0.80:

    print("Species identified successfully")

    # 3. Display detection information

    print("Species:", detection["species"])
    print("Confidence:", detection["confidence"])
    print("Animal count:", detection["animal_count"])

else:

    print("Species identification uncertain")

# 4. Display all supported species

species_list = ["Elephant", "Wild Boar", "Monkey", "Deer"]

print("\nSupported species:")

for species in species_list:
    print(species)
