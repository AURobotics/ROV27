import numpy as np
import cv2
import time

def underwater_white_balance(image):
    # Split Image
    b , g , r = cv2.split(image)

    # Calculate mean for each color
    mean_b = np.mean(b)
    mean_g = np.mean(g)
    mean_r = np.mean(r)

    # Calculate gain
    gain_b = np.float32(mean_g / (mean_b + 1e-6))
    gain_r = np.float32(mean_g / (mean_r + 1e-6))

    # Calculate Corrected
    corrected_b = b.astype(np.float32) * gain_b
    corrected_r = r.astype(np.float32) * gain_r

    # Merge Corrected Channel
    corrected = cv2.merge((corrected_b,g.astype(np.float32),corrected_r))

    corrected = np.clip(corrected,0,255).astype(np.uint8)

    return corrected


def clahe_RGB(image):
    # Split image
    b , g ,r = cv2.split(image)

    # Create CLAHE 
    clahe = cv2.createCLAHE(
        clipLimit = 2,
        tileGridSize= (8,8) 
    )

    #Apply CLAHE for each channel
    b_clahe = clahe.apply(b)
    g_clahe = clahe.apply(g)
    r_clahe = clahe.apply(r)

    #Merge channels
    corrected = cv2.merge((b_clahe,g_clahe,r_clahe))

    return corrected



