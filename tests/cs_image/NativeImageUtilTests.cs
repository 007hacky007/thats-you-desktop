// Tests for unity/Port/Stubs/PS4Native/Image/NativeImageUtil.cs (built by tests/test_port_image_cs.py).

using PortAudio.Tests;

public static class NativeImageUtilTests
{
    // A phone portrait as the game handles it: 480x640 RGBA in a fixed buffer of the same size.
    private static byte[] Portrait()
    {
        var img = new byte[480 * 640 * 4];
        for (int y = 0; y < 640; y++)
            for (int x = 0; x < 480; x++)
            {
                int o = (y * 480 + x) * 4;
                img[o] = (byte)(x * 255 / 479);
                img[o + 1] = (byte)(y * 255 / 639);
                img[o + 2] = 7;
                img[o + 3] = 255;
            }
        return img;
    }

    [PaTest]
    public static void PortraitBecomesASquareThumbnail()
    {
        byte[] img = Portrait();
        PaAssert.True(NativeImageUtil.Crop(img, 4, 480, 640, 0, 80, 480, 480) == 0, "crop");
        PaAssert.True(img[1] == 80 * 255 / 639, "crop keeps the wanted rows");
        PaAssert.True(NativeImageUtil.Rescale(img, 480, 480, 50, 50) == 0, "rescale of an image smaller than its buffer");
        int last = (49 * 50 + 49) * 4;
        PaAssert.True(img[0] < 6 && img[last] > 249, "left to right");
        PaAssert.True(img[1] < 40 && img[last + 1] > 215, "top to bottom");
        PaAssert.True(img[last + 2] == 7 && img[last + 3] == 255, "blue and alpha");
    }

    [PaTest]
    public static void CropTakesTheMiddleOfAWideImage()
    {
        var img = new byte[4 * 2 * 4];
        for (int i = 0; i < img.Length; i++)
            img[i] = (byte)(i / 4);
        PaAssert.True(NativeImageUtil.Crop(img, 4, 4, 2, 1, 0, 2, 2) == 0);
        PaAssert.True(img[0] == 1 && img[4] == 2 && img[8] == 5 && img[12] == 6);
    }

    [PaTest]
    public static void EnlargingAndBadSizes()
    {
        var img = new byte[4 * 4 * 4];
        img[0] = 9;
        PaAssert.True(NativeImageUtil.Rescale(img, 1, 1, 4, 4) == 0 && img[60] == 9, "enlarge");
        PaAssert.True(NativeImageUtil.Rescale(img, 5, 4, 2, 2) < 0, "larger than the buffer");
        PaAssert.True(NativeImageUtil.Rescale(img, 0, 4, 2, 2) < 0, "empty");
        PaAssert.True(NativeImageUtil.Rescale(img, 2, 2, 5, 4) < 0, "result larger than the buffer");
        PaAssert.True(NativeImageUtil.Crop(img, 4, 4, 4, uint.MaxValue, 0, 2, 2) < 0, "x overflows");
        PaAssert.True(NativeImageUtil.Crop(null, 4, 4, 4, 0, 0, 2, 2) < 0, "no image");
    }
}
