import CitizenShell from "@/components/citizen/CitizenShell";
import HomeInfo from "@/components/home/HomeInfo";
import HomeStory from "@/components/home/HomeStory";

export default function HomePage() {
  return (
    <CitizenShell wide>
      <HomeStory />
      <HomeInfo />
    </CitizenShell>
  );
}
