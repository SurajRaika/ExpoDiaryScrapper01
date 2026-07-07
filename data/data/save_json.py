import json

def save(data):

    with open("exhibitors.json","w") as file:

        json.dump(data,file,indent=4)

    print("JSON Saved")