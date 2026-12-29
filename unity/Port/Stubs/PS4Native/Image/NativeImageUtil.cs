// Managed version of the PS4 plugin "NativeImageUtil", which makes the small player thumbnails.
// There is no such library on the host, and the game calls it from worker threads that do not
// catch exceptions, so a missing plugin would stop every later thumbnail.
//
// Both calls work in place on RGBA rows. The buffer may be larger than the image (the game keeps
// one fixed buffer). They return 0, or a negative number for sizes the buffer cannot hold.

using System;

public class NativeImageUtil
{
    private const int BadSize = -1;

    public static int Crop(byte[] img, uint pixelSizeBytes, uint imgWidth, uint imgHeight, uint x, uint y, uint newWidth, uint newHeight)
    {
        if (img == null || newWidth == 0 || newHeight == 0 || (ulong)x + newWidth > imgWidth || (ulong)y + newHeight > imgHeight
            || !Fits(img, imgWidth, imgHeight, pixelSizeBytes))
        {
            return BadSize;
        }
        int size = (int)pixelSizeBytes, row = (int)newWidth * size;
        for (int r = 0; r < newHeight; r++)
        {
            Buffer.BlockCopy(img, ((r + (int)y) * (int)imgWidth + (int)x) * size, img, r * row, row);
        }
        return 0;
    }

    // Each new pixel is the average of the block of old pixels it covers.
    public static int Rescale(byte[] img, uint imgWidth, uint imgHeight, uint scaledWidth, uint scaledHeight)
    {
        if (img == null || scaledWidth == 0 || scaledHeight == 0 || !Fits(img, imgWidth, imgHeight, 4)
            || !Fits(img, scaledWidth, scaledHeight, 4))
        {
            return BadSize;
        }
        int w = (int)imgWidth, h = (int)imgHeight, sw = (int)scaledWidth, sh = (int)scaledHeight;
        var result = new byte[sw * sh * 4];
        for (int y = 0; y < sh; y++)
        {
            int top = (int)((long)y * h / sh), bottom = Math.Max(top + 1, (int)((long)(y + 1) * h / sh));
            for (int x = 0; x < sw; x++)
            {
                int left = (int)((long)x * w / sw), right = Math.Max(left + 1, (int)((long)(x + 1) * w / sw));
                long count = (long)(bottom - top) * (right - left);
                for (int c = 0; c < 4; c++)
                {
                    long sum = 0;
                    for (int j = top; j < bottom; j++)
                        for (int i = left; i < right; i++)
                            sum += img[(j * w + i) * 4 + c];
                    result[(y * sw + x) * 4 + c] = (byte)((sum + count / 2) / count);
                }
            }
        }
        Buffer.BlockCopy(result, 0, img, 0, result.Length);
        return 0;
    }

    private static bool Fits(byte[] img, uint width, uint height, uint pixelSize)
    {
        return width > 0 && height > 0 && pixelSize > 0 && width <= 16384 && height <= 16384 && pixelSize <= 16
            && (long)width * height * pixelSize <= img.Length;
    }
}
